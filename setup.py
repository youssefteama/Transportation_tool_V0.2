import database as db
import os

def setup_environment():
    # Create necessary directories
    os.makedirs('instance', exist_ok=True)
    os.makedirs('uploads', exist_ok=True)
    os.makedirs('static/output', exist_ok=True)
    
    # Initialize database
    db.init_db()
    print("Database initialized successfully!")
    
    # Create a sample Excel file for testing
    import pandas as pd
    sample_data = {
        'emp_id': ['EMP001', 'EMP002', 'EMP003'],
        'name': ['John Doe', 'Jane Smith', 'Bob Johnson'],
        'latitude': [12.9716, 12.9352, 12.9667],
        'longitude': [77.5946, 77.6245, 77.7500],
        'monday': [1, 1, 0],
        'tuesday': [1, 1, 1],
        'wednesday': [1, 0, 1],
        'thursday': [1, 1, 1],
        'friday': [1, 1, 0],
        'saturday': [0, 0, 0],
        'sunday': [0, 0, 0],
        'shift_time': ['9:00-17:00', '8:00-16:00', '10:00-18:00']
    }
    df = pd.DataFrame(sample_data)
    df.to_excel('uploads/sample_data.xlsx', index=False)
    print("Sample data file created at 'uploads/sample_data.xlsx'")

if __name__ == '__main__':
    setup_environment()
    print("\nSetup completed! You can now run the application using:")
    print("flask run") 