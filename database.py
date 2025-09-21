# database.py
import sqlite3
import pandas as pd
import os

DATABASE_PATH = os.path.join('instance', 'employees.db')
UPLOAD_FOLDER = 'uploads'

def get_db_connection():
    """Establishes a connection to the SQLite database."""
    # Ensure instance folder exists
    os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row # Return rows as dictionary-like objects
    return conn

def init_db():
    """Initializes the database schema."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Drop existing tables if they exist
    cursor.execute("DROP TABLE IF EXISTS employees;")
    
    # Create employees table
    cursor.execute("""
    CREATE TABLE employees (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        emp_id TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        latitude REAL NOT NULL,
        longitude REAL NOT NULL,
        monday INTEGER NOT NULL DEFAULT 0,
        tuesday INTEGER NOT NULL DEFAULT 0,
        wednesday INTEGER NOT NULL DEFAULT 0,
        thursday INTEGER NOT NULL DEFAULT 0,
        friday INTEGER NOT NULL DEFAULT 0,
        saturday INTEGER NOT NULL DEFAULT 0,
        sunday INTEGER NOT NULL DEFAULT 0,
        shift_time TEXT NOT NULL DEFAULT 'N/A'
    );
    """)
    
    conn.commit()
    conn.close()
    print("Database initialized successfully.")

def load_excel_to_db(file_path):
    """Reads an Excel file and populates the database, overwriting existing data."""
    try:
        df = pd.read_excel(file_path, dtype={'emp_id': str}) # Read emp_id as string
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_') # Normalize column names

        required_cols = {'emp_id', 'name', 'latitude', 'longitude', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'shift_time'}
        if not required_cols.issubset(df.columns):
            missing = required_cols - set(df.columns)
            raise ValueError(f"Missing required columns in Excel file: {missing}")

        # Convert Yes/No to 1/0
        day_cols = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
        for col in day_cols:
             # Handle potential variations in Yes/No casing and types
            df[col] = df[col].apply(lambda x: 1 if str(x).strip().lower() == 'yes' else 0)

         # Ensure lat/lon are numeric
        df['latitude'] = pd.to_numeric(df['latitude'], errors='coerce')
        df['longitude'] = pd.to_numeric(df['longitude'], errors='coerce')
        df.dropna(subset=['latitude', 'longitude'], inplace=True) # Drop rows with invalid coordinates

        # Ensure shift_time is string
        df['shift_time'] = df['shift_time'].astype(str).str.strip()


        conn = get_db_connection()
        cursor = conn.cursor()
        # Clear existing data before loading new default data
        cursor.execute("DELETE FROM employees;")
        conn.commit()

        # Insert new data
        df.to_sql('employees', conn, if_exists='append', index=False)
        conn.commit()
        conn.close()
        print(f"Successfully loaded {len(df)} records from {os.path.basename(file_path)}.")
        return True, f"Successfully loaded {len(df)} records."

    except FileNotFoundError:
        return False, "Error: Excel file not found."
    except ValueError as ve:
         return False, str(ve)
    except Exception as e:
        print(f"Error loading Excel to DB: {e}")
        return False, f"An error occurred processing the Excel file: {e}"

def update_employee_schedule(emp_id, day, shift_time, needs_ride=True):
    """
    Updates an employee's schedule for a specific day and shift.
    Optimized to handle multiple updates efficiently.

    Args:
        emp_id (str): Employee ID
        day (str): Day of the week (lowercase)
        shift_time (str): Shift time
        needs_ride (bool): Whether the employee needs a ride

    Returns:
        tuple: (success, message)
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # First check if employee exists
        cursor.execute("SELECT emp_id FROM employees WHERE emp_id = ?", (emp_id,))
        if not cursor.fetchone():
            return False, f"Employee ID {emp_id} not found"

        # Update the specific day column
        day_column = day.lower()
        if day_column not in ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']:
            return False, f"Invalid day: {day}"

        # Update both the day flag and shift time in a single query
        cursor.execute(f"""
            UPDATE employees 
            SET {day_column} = ?, shift_time = ?
            WHERE emp_id = ?
        """, (1 if needs_ride else 0, shift_time, emp_id))
        
        conn.commit()
        return True, f"Schedule updated for {day}"
        
    except Exception as e:
        conn.rollback()
        return False, f"Database error: {str(e)}"
    finally:
        conn.close()

def get_employees_for_clustering():
    """
    Fetches all employee data relevant for clustering.
    Optimized to handle multiple day requests efficiently.
    """
    conn = get_db_connection()
    try:
        # Fetch all data with proper indexing
        df = pd.read_sql_query("""
            SELECT 
                emp_id,
                name,
                latitude,
                longitude,
                monday,
                tuesday,
                wednesday,
                thursday,
                friday,
                saturday,
                sunday,
                shift_time
            FROM employees
            WHERE monday = 1 
               OR tuesday = 1 
               OR wednesday = 1 
               OR thursday = 1 
               OR friday = 1 
               OR saturday = 1 
               OR sunday = 1
        """, conn)
        
        return df
        
    except Exception as e:
        print(f"Error fetching employees from DB: {e}")
        return pd.DataFrame()
    finally:
        conn.close()

# You might need a function to add a completely new employee if requested via form
# def add_new_employee_request(emp_id, name, lat, lon, day, shift_time):
#     # Implementation to insert a new row if emp_id doesn't exist
#     pass

# Initialize db if script is run directly (for setup)
if __name__ == '__main__':
    print("Initializing database...")
    init_db()
    print("Creating uploads directory...")
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    print("Setup complete. You may need to create an initial employees.xlsx file.")