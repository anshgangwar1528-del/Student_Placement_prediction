import threading
import os
import io
import joblib
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
frontend_url = os.environ.get('FRONTEND_URL', 'http://localhost:5173')
CORS(app, resources={r"/*": {"origins": [frontend_url, "https://hiresense-n43o.onrender.com", "http://127.0.0.1:5173"]}})

# Model configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, 'Model', 'placement_model.pkl')

model = None
loading_error = None
loading_status = "Waiting to start..."

def load_model():
    global model, loading_error, loading_status
    try:
        if os.path.exists(MODEL_PATH):
            loading_status = "Importing heavy libraries (sklearn/numpy)..."
            print(loading_status)
            
            # This is where it usually hangs
            import sklearn
            import numpy
            
            loading_status = f"Reading model file from {MODEL_PATH}..."
            print(loading_status)
            model = joblib.load(MODEL_PATH)
            
            loading_status = "Ready"
            print("Model successfully loaded.")
        else:
            loading_error = "Model file not found"
            loading_status = "Failed: File not found"
    except Exception as e:
        loading_error = str(e)
        loading_status = f"Failed: {loading_error}"
        print(f"Error loading model: {loading_error}")

# Start background loading
threading.Thread(target=load_model, daemon=True).start()

# Patch for scikit-learn version mismatch (the '_name_to_fitted_passthrough' error)
if model is not None:
    try:
        from sklearn.pipeline import Pipeline
        from sklearn.compose import ColumnTransformer
        
        def patch_transformer(transformer):
            if isinstance(transformer, ColumnTransformer):
                if not hasattr(transformer, '_name_to_fitted_passthrough'):
                    transformer._name_to_fitted_passthrough = {}
            if hasattr(transformer, 'transformers_'):
                for name, trans, cols in transformer.transformers_:
                    patch_transformer(trans)

        if isinstance(model, Pipeline):
            for step_name, step_obj in model.named_steps.items():
                patch_transformer(step_obj)
        else:
            patch_transformer(model)
        print("Applied compatibility patches to the model.")
    except Exception as patch_err:
        print(f"Compatibility patch failed (may not be needed): {patch_err}")

# Expected features based on the model's pipeline
EXPECTED_FEATURES = [
    'Age', 'Gender', 'Degree', 'Specialization', 'CGPA', 'Internships', 
    'Projects', 'Coding_Skills', 'Communication_Skills', 'Aptitude_Test_Score', 
    'Soft_Skills_Rating', 'Certifications', 'Backlogs'
]

@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'success',
        'model_loaded': model is not None,
        'loading_status': loading_status,
        'loading_error': loading_error
    })

@app.route('/', methods=['GET'])
def home():
    return jsonify({
        'status': 'success',
        'message': 'Student Placement Prediction API is running!',
        'model_status': 'Ready' if model is not None else 'Loading in background...',
        'endpoints': ['/predict (POST)', '/predict_csv (POST)', '/health (GET)']
    })

@app.route('/predict', methods=['POST'])
def predict_single():
    if model is None:
        return jsonify({
            'error': 'Model is not loaded.',
            'details': loading_error
        }), 500
        
    try:
        print(">>> Request received for /predict. Loading Pandas...", flush=True)
        import pandas as pd
        data = request.json
        df = pd.DataFrame([data])
        
        # Ensure all expected columns are present
        for col in EXPECTED_FEATURES:
            if col not in df.columns:
                df[col] = 'Unknown' if col in ['Gender', 'Degree', 'Specialization'] else 0

        # Reorder to match model expected features
        df = df[EXPECTED_FEATURES]

        prediction = model.predict(df)[0]
        # Check if predict_proba exists
        if hasattr(model, "predict_proba"):
            probability = model.predict_proba(df)[0][1]
        else:
            probability = 1.0 if prediction == 1 else 0.0
            
        return jsonify({
            'placement': int(prediction),
            'probability': float(probability)
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 400

@app.route('/predict_csv', methods=['POST'])
def predict_csv():
    if model is None:
        return jsonify({
            'error': 'Model is not loaded.',
            'details': loading_error
        }), 500
        
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
        
    try:
        print(">>> Request received for /predict_csv. Loading Pandas...", flush=True)
        import pandas as pd
        if file.filename.endswith('.csv'):
            df = pd.read_csv(file)
        elif file.filename.endswith(('.xls', '.xlsx')):
            df = pd.read_excel(file)
        else:
            return jsonify({'error': 'Unsupported file format. Please upload CSV or Excel.'}), 400
            
        original_df = df.copy()
        
        # Ensure all expected features exist
        for col in EXPECTED_FEATURES:
            if col not in df.columns:
                df[col] = 'Unknown' if col in ['Gender', 'Degree', 'Specialization'] else 0
                
        df_model = df[EXPECTED_FEATURES]
        
        predictions = model.predict(df_model)
        
        original_df['Prediction'] = predictions
        original_df['Placement_Status'] = original_df['Prediction'].map({1: 'Placed', 0: 'Not Placed'})
        
        placed_count = int((predictions == 1).sum())
        not_placed_count = int((predictions == 0).sum())
        
        output = io.StringIO()
        original_df.to_csv(output, index=False)
        csv_content = output.getvalue()
        
        return jsonify({
            'stats': {
                'placed': placed_count,
                'not_placed': not_placed_count
            },
            'csv_content': csv_content
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 400

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    print(f"Backend running on http://localhost:{port}")
    app.run(host='0.0.0.0', port=port)
