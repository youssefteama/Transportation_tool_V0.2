# app.py
import os
import database as db
import clustering
import requests # For Slack notifications
from flask import (
    Flask, request, render_template, redirect, url_for,
    flash, send_from_directory, jsonify
)
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
import logging

load_dotenv() # Load environment variables from .env file

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY', 'default_secret_key')
app.config['UPLOAD_FOLDER'] = db.UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = clustering.OUTPUT_FOLDER

# Ensure upload and output folders exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

# --- Slack Integration ---
SLACK_WEBHOOK_URL = os.getenv('SLACK_WEBHOOK_URL')

def send_slack_notification(message, is_emergency=False):
    """Send a notification to Slack."""
    if not SLACK_WEBHOOK_URL:
        logging.warning("Slack webhook URL not configured. Skipping notification.")
        return
    
    try:
        # Enhance emergency message text for clarity
        prefix = "🚨 *EMERGENCY REQUEST* 🚨\n" if is_emergency else ""
        full_message = prefix + message
        
        payload = {
            "text": full_message,
            "username": "Car Management System",
            "icon_emoji": "🚨" if is_emergency else "🚗" # Keep distinct icon
        }
        
        # Removed channel override - rely on webhook's default channel setting in Slack
        # if is_emergency:
            # payload["channel"] = "#emergency-car-requests"
        
        response = requests.post(SLACK_WEBHOOK_URL, json=payload, timeout=10) # Added timeout
        response.raise_for_status() # Check for HTTP errors
        logging.info("Slack notification sent successfully")
        
    except requests.exceptions.Timeout:
        logging.error(f"Slack notification timed out: {full_message[:100]}...")
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to send Slack notification: {e} (Status code: {e.response.status_code if e.response else 'N/A'})")
    except Exception as e:
        logging.error(f"Unexpected error sending Slack notification: {e}")


# --- Routes ---
@app.route('/')
def index():
    """Renders the main page."""
    return render_template('index.html')

@app.route('/upload_excel', methods=['POST'])
def upload_excel():
    """Handles Excel file upload and loads data into the database."""
    if 'employee_excel' not in request.files:
        flash('No file part', 'error')
        return redirect(url_for('index'))

    file = request.files['employee_excel']
    if file.filename == '':
        flash('No selected file', 'error')
        return redirect(url_for('index'))

    if file and file.filename.endswith('.xlsx'):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        try:
            file.save(filepath)
            # Initialize DB schema first (clears old data)
            # db.init_db() # Uncomment if you want upload to always reset the DB
            success, message = db.load_excel_to_db(filepath)
            if success:
                flash(f'File "{filename}" uploaded and processed successfully. {message}', 'success')
                send_slack_notification(f"System Alert: Employee data updated from file '{filename}'.")
            else:
                flash(f'Error processing file "{filename}": {message}', 'error')
            # Clean up uploaded file? Optional.
            # os.remove(filepath)
        except Exception as e:
             flash(f'An error occurred during file upload: {e}', 'error')
        return redirect(url_for('index'))
    else:
        flash('Invalid file type. Please upload a .xlsx file.', 'error')
        return redirect(url_for('index'))


@app.route('/request_car', methods=['POST'])
def request_car():
    """Handles a request to add/ensure a car for an employee on specific days/shift."""
    data = request.get_json()
    emp_id = data.get('emp_id')
    days = data.get('days', [])  # Get days as an array, default to empty list
    shift_time = data.get('shift_time')
    location = data.get('location')  # Get location if provided

    if not emp_id or not days or not shift_time:
        return jsonify({'status': 'error', 'message': 'Missing required fields.'}), 400

    # Process each day
    success_count = 0
    error_messages = []
    
    for day in days:
        # Use update_employee_schedule to set the flag for the day to 1 (needs ride)
        success, message = db.update_employee_schedule(emp_id, day, shift_time, needs_ride=True)
        
        if success:
            success_count += 1
        else:
            error_messages.append(f"Error for {day}: {message}")

    if success_count > 0:
        # Send Slack notification
        days_str = ", ".join([d.capitalize() for d in days])
        location_info = f" at {location}" if location else ""
        slack_message = (f"Car requested for Employee ID *{emp_id}*{location_info} "
                         f"on *{days_str}* at *{shift_time}*.")
        send_slack_notification(slack_message)
        
        if error_messages:
            # Some days succeeded, some failed
            return jsonify({
                'status': 'partial_success', 
                'message': f"Successfully processed {success_count} days. Errors: {'; '.join(error_messages)}"
            })
        else:
            # All days succeeded
            return jsonify({'status': 'success', 'message': f"Car requested for {success_count} days."})
    else:
        # All days failed
        return jsonify({'status': 'error', 'message': '; '.join(error_messages)}), 500


@app.route('/cancel_car', methods=['POST'])
def cancel_car():
    """Handles a request to cancel a car for an employee on specific days/shift."""
    data = request.get_json()
    emp_id = data.get('emp_id')
    days = data.get('days', [])  # Get days as an array, default to empty list
    shift_time = data.get('shift_time')

    if not emp_id or not days or not shift_time:
        return jsonify({'status': 'error', 'message': 'Missing required fields.'}), 400

    # Process each day
    success_count = 0
    error_messages = []
    
    for day in days:
        # Use update_employee_schedule to set the flag for the day to 0 (doesn't need ride)
        success, message = db.update_employee_schedule(emp_id, day, shift_time, needs_ride=False)
        
        if success:
            success_count += 1
        else:
            error_messages.append(f"Error for {day}: {message}")

    if success_count > 0:
        # Send Slack notification
        days_str = ", ".join([d.capitalize() for d in days])
        slack_message = (f"Car canceled for Employee ID *{emp_id}* "
                         f"on *{days_str}* at *{shift_time}*.")
        send_slack_notification(slack_message)
        
        if error_messages:
            # Some days succeeded, some failed
            return jsonify({
                'status': 'partial_success', 
                'message': f"Successfully processed {success_count} days. Errors: {'; '.join(error_messages)}"
            })
        else:
            # All days succeeded
            return jsonify({'status': 'success', 'message': f"Car canceled for {success_count} days."})
    else:
        # All days failed
        return jsonify({'status': 'error', 'message': '; '.join(error_messages)}), 500


@app.route('/run_clustering', methods=['POST'])
def run_clustering_endpoint():
    """
    Fetches data, runs clustering, saves results, and offers download.
    Includes improved error handling and validation.
    """
    try:
        # 1. Fetch current data from DB with validation
        employees_df = db.get_employees_for_clustering()
        if employees_df.empty:
            flash("No employee data available in the database.", "warning")
            return jsonify({'status': 'warning', 'message': 'No data to cluster.'}), 404

        # Validate data structure
        required_columns = ['emp_id', 'name', 'latitude', 'longitude', 'shift_time']
        missing_columns = [col for col in required_columns if col not in employees_df.columns]
        if missing_columns:
            error_msg = f"Missing required columns: {', '.join(missing_columns)}"
            flash(error_msg, "error")
            return jsonify({'status': 'error', 'message': error_msg}), 500

        # Validate data types and ranges
        try:
            employees_df['latitude'] = employees_df['latitude'].astype(float)
            employees_df['longitude'] = employees_df['longitude'].astype(float)
            
            # Check for valid coordinate ranges
            invalid_coords = employees_df[
                (employees_df['latitude'] < -90) | (employees_df['latitude'] > 90) |
                (employees_df['longitude'] < -180) | (employees_df['longitude'] > 180)
            ]
            if not invalid_coords.empty:
                error_msg = f"Invalid coordinates found for employees: {', '.join(invalid_coords['emp_id'])}"
                flash(error_msg, "error")
                return jsonify({'status': 'error', 'message': error_msg}), 500
        except ValueError as e:
            error_msg = f"Invalid coordinate data: {str(e)}"
            flash(error_msg, "error")
            return jsonify({'status': 'error', 'message': error_msg}), 500

        # 2. Run clustering algorithm with timeout
        try:
            assignments_df, cluster_message = clustering.assign_cars(employees_df)
        except Exception as e:
            error_msg = f"Clustering algorithm error: {str(e)}"
            flash(error_msg, "error")
            return jsonify({'status': 'error', 'message': error_msg}), 500

        if assignments_df is None:
            flash(f"Clustering process issue: {cluster_message}", "error")
            return jsonify({'status': 'error', 'message': cluster_message}), 500

        # Validate clustering results
        if assignments_df.empty:
            flash("No assignments were generated.", "warning")
            return jsonify({'status': 'warning', 'message': 'No assignments generated.'}), 404

        # 3. Save results to an Excel file
        output_filename = "optimized_car_assignments.xlsx"
        try:
            output_path, save_message = clustering.save_assignments_to_excel(assignments_df, output_filename)
        except Exception as e:
            error_msg = f"Error saving assignments: {str(e)}"
            flash(error_msg, "error")
            return jsonify({'status': 'error', 'message': error_msg}), 500

        if output_path:
            flash(f"Clustering complete. {save_message}", "success")
            send_slack_notification(f"System Alert: Car assignments generated. File: '{output_filename}' is ready for download.")
            return jsonify({
                'status': 'success',
                'message': 'Clustering complete. File ready for download.',
                'download_url': url_for('download_file', filename=output_filename)
            })
        else:
            error_msg = f"Failed to save assignments: {save_message}"
            flash(error_msg, "error")
            return jsonify({'status': 'error', 'message': error_msg}), 500

    except Exception as e:
        error_msg = f"Unexpected error during clustering: {str(e)}"
        flash(error_msg, "error")
        return jsonify({'status': 'error', 'message': error_msg}), 500

@app.route('/download/<filename>')
def download_file(filename):
    """Serves the generated output file for download."""
    safe_path = os.path.abspath(os.path.join(app.config['OUTPUT_FOLDER'], filename))
    # Security check: ensure the path is within the intended directory
    if not safe_path.startswith(os.path.abspath(app.config['OUTPUT_FOLDER'])):
        return "Access denied", 403
    try:
        return send_from_directory(app.config['OUTPUT_FOLDER'], filename, as_attachment=True)
    except FileNotFoundError:
         return "File not found", 404

@app.route('/emergency_car_request', methods=['POST'])
def emergency_car_request():
    """Handle emergency car requests, update employee schedule, and send immediate Slack notifications."""
    conn = None # Initialize conn
    try:
        data = request.json
        
        # Validate required fields
        if not all(key in data for key in ['emp_id', 'location', 'day', 'shift_time']):
            return jsonify({'status': 'error', 'message': 'Missing required fields'}), 400
        
        emp_id = data['emp_id']
        location = data['location']
        day = data['day'].lower() # Ensure lowercase day
        shift_time = data['shift_time'] # Should be "Emergency Car (NOW)"
        
        # Connect to DB
        conn = db.get_db_connection()
        cursor = conn.cursor()
        
        # Get employee name (optional but good for message)
        cursor.execute("SELECT name FROM employees WHERE emp_id = ?", (emp_id,))
        result = cursor.fetchone()
        
        if not result:
            return jsonify({'status': 'error', 'message': f'Employee ID {emp_id} not found'}), 404
        
        employee_name = result[0]
        
        # --- IMPORTANT: Update the employees table schedule --- 
        success, db_message = db.update_employee_schedule(emp_id, day, shift_time, needs_ride=True)
        
        if not success:
             # If update failed (e.g., invalid day, DB error), return error
             logging.error(f"Failed to update employee schedule during emergency request for {emp_id}: {db_message}")
             return jsonify({'status': 'error', 'message': f'Database update failed: {db_message}'}), 500
        # -----------------------------------------------------

        # Send emergency notification to Slack
        slack_message = (f"*Employee:* {employee_name} (ID: {emp_id})\n" 
                         f"*Location:* {location}\n" 
                         f"*Day:* {day.capitalize()}\n" 
                         f"*Time:* {shift_time}\n\n" 
                         f"Please dispatch a car immediately!")
        
        send_slack_notification(slack_message, is_emergency=True)
        
        # Removed redundant INSERT into non-existent car_requests table
        # cursor.execute("""
        #     INSERT INTO car_requests (emp_id, day, shift_time, location, is_emergency, status, created_at)
        #     VALUES (?, ?, ?, ?, 1, 'pending', datetime('now'))
        # """, (emp_id, day, shift_time, location))
        
        # Commit changes from update_employee_schedule (handled within that function now)
        # conn.commit() # Commit is handled by update_employee_schedule
        
        return jsonify({
            'status': 'success',
            'message': 'Emergency car request sent successfully. Schedule updated. A driver will contact you shortly.'
        })
        
    except Exception as e:
        logging.error(f"Error processing emergency car request: {e}")
        # Ensure rollback if conn was established and an error occurred before update_employee_schedule committed
        # Note: update_employee_schedule handles its own rollback/commit
        # if conn: 
        #     conn.rollback()
        return jsonify({'status': 'error', 'message': str(e)}), 500
    finally:
        if conn:
            conn.close()

if __name__ == '__main__':
    # Run python database.py once first if you haven't initialized the DB
    # Example: python database.py
    print("Starting Flask app...")
    app.run(debug=True) # debug=True for development, set to False for production