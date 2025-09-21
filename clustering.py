# clustering.py
import pandas as pd
# import numpy as np # Removed unused import
import math
import os
import requests
import logging
from dotenv import load_dotenv
import openpyxl
from openpyxl.utils import get_column_letter # Import explicitly

load_dotenv() # Load environment variables

# --- Configuration from Environment Variables ---
OUTPUT_FOLDER = 'outputs'
# OSRM and Location Config
OSRM_URL = os.getenv('OSRM_URL', "http://router.project-osrm.org/route/v1/driving/")
try:
    # Default coordinates for Cairo region if not specified in .env
    TERMINAL_LOCATION = (float(os.getenv('TERMINAL_LAT', '30.0444')), float(os.getenv('TERMINAL_LON', '31.2357')))  # Cairo
    DESTINATION_LOCATION = (float(os.getenv('DESTINATION_LAT', '30.0571')), float(os.getenv('DESTINATION_LON', '31.2272')))  # Different location in Cairo
except ValueError:
    logging.error("Invalid TERMINAL/DESTINATION coordinates in .env file. Using Cairo coordinates.")
    TERMINAL_LOCATION = (30.0444, 31.2357)  # Cairo default
    DESTINATION_LOCATION = (30.0571, 31.2272)  # Cairo default

# Grouping Config
EARTH_RADIUS = 6371  # Earth's radius in kilometers
try:
    MAX_GROUP_RADIUS = float(os.getenv('MAX_GROUP_RADIUS', '7'))  # Changed default from 4 to 7 km
    MAX_CAR_CAPACITY = int(os.getenv('MAX_CAR_CAPACITY', '3'))  # Max employees for a 'Car'
    MAX_BUS_CAPACITY = int(os.getenv('MAX_BUS_CAPACITY', '7'))  # Max employees for a 'Bus'
except ValueError:
     logging.error("Invalid numeric value for clustering capacity/radius in .env. Using defaults.")
     MAX_GROUP_RADIUS = 7.0  # Changed from 4.0 to 7.0
     MAX_CAR_CAPACITY = 3
     MAX_BUS_CAPACITY = 7


# --- Helper Functions (from your code) ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def haversine(lat1, lon1, lat2, lon2):
    """Calculate distance between two coordinates using the Haversine formula."""
    if not all(isinstance(coord, (int, float)) for coord in [lat1, lon1, lat2, lon2]):
         logging.warning(f"Invalid coordinate types for haversine: {lat1},{lon1} & {lat2},{lon2}")
         return float('inf') # Return infinity if coordinates invalid
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS * c

def calculate_route(group_members):
    """Calculate the route distance and duration using OSRM."""
    if not group_members:
        return None, None

    # Use the first employee's location as the terminal
    first_employee = group_members[0]
    terminal_location = (first_employee['latitude'], first_employee['longitude'])
    
    # Set destination to the specified coordinates
    destination_location = (30.075286, 31.020108)  # Note: OSRM expects (lat, lon)

    # Format: longitude,latitude (OSRM format)
    coordinates = [f"{terminal_location[1]},{terminal_location[0]}"]  # Start at first employee
    for person in group_members:
        coordinates.append(f"{person['longitude']},{person['latitude']}")
    coordinates.append(f"{destination_location[1]},{destination_location[0]}")  # End at destination

    # Filter out potential invalid coordinate strings
    valid_coordinates = [coord for coord in coordinates if isinstance(coord, str) and ',' in coord]

    if len(valid_coordinates) < 2:  # Need at least start and end
        logging.warning(f"Not enough valid coordinates for OSRM call for group starting with {group_members[0].get('name', 'N/A')}")
        return None, None

    url = f"{OSRM_URL}{';'.join(valid_coordinates)}?overview=false"
    logging.info(f"Calculating route from {terminal_location} to {destination_location}")

    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()

        route_data = response.json()
        if route_data and 'routes' in route_data and route_data['routes']:
            distance = route_data['routes'][0].get('distance')
            duration = route_data['routes'][0].get('duration')

            if distance is not None and duration is not None:
                distance_km = distance / 1000  # Convert meters to km
                duration_min = duration / 60   # Convert seconds to minutes
                return round(distance_km, 2), round(duration_min, 2)
            else:
                logging.warning("OSRM response missing distance or duration.")
                return None, None
        else:
            logging.warning(f"Invalid OSRM response format or empty routes: {route_data.get('code', 'N/A')}")
            return None, None

    except requests.exceptions.Timeout:
        logging.error(f"OSRM request timed out for URL: {url}")
        return None, None
    except requests.exceptions.RequestException as e:
        logging.error(f"Error calculating route via OSRM: {e}")
        return None, None
    except Exception as e:
        logging.error(f"Unexpected error during route calculation: {e}")
        return None, None


def group_people_for_day_shift(employees_for_shift):
    """
    Group employees for a specific day and shift based on proximity to depot.
    Groups people into cars (max 3) or buses (max 7) based on distance from depot.
    """
    if not employees_for_shift:
        return []

    # IBM Giza Egypt coordinates (destination)
    DESTINATION = (30.075286, 31.020108)
    
    # Calculate distance from depot for each employee
    for emp in employees_for_shift:
        emp['distance_from_depot'] = haversine(
            TERMINAL_LOCATION[0], TERMINAL_LOCATION[1],
            emp['latitude'], emp['longitude']
        )
    
    # Sort employees by distance from depot (closest first)
    employees_sorted = sorted(employees_for_shift, key=lambda x: x['distance_from_depot'])
    
    groups_for_shift = []
    car_count, bus_count = 1, 1
    
    while employees_sorted:
        # Take the closest remaining employee as seed
        seed = employees_sorted.pop(0)
        current_group = [seed]
        
        # Find nearby employees within MAX_GROUP_RADIUS
        nearby_employees = []
        for emp in employees_sorted[:]:  # Iterate over a copy
            dist = haversine(
                seed['latitude'], seed['longitude'],
                emp['latitude'], emp['longitude']
            )
            if dist <= MAX_GROUP_RADIUS:
                nearby_employees.append(emp)
                employees_sorted.remove(emp)
        
        # Sort nearby employees by distance from seed
        nearby_employees.sort(key=lambda x: haversine(
            seed['latitude'], seed['longitude'],
            x['latitude'], x['longitude']
        ))
        
        # Add to current group up to bus capacity
        current_group.extend(nearby_employees[:MAX_BUS_CAPACITY-1])
        
        # Determine vehicle type
        if len(current_group) <= MAX_CAR_CAPACITY:
            vehicle_id = f"Car {car_count}"
            car_count += 1
        else:
            vehicle_id = f"Bus {bus_count}"
            bus_count += 1
        
        groups_for_shift.append((vehicle_id, current_group))
    
    return groups_for_shift

# --- Main Function for Flask App ---

def assign_cars(employees_df):
    """
    Performs grouping using proximity logic and calculates routes.
    Replaces the K-Means based function.

    Args:
        employees_df (pd.DataFrame): DataFrame from DB with columns like
                                     emp_id, name, latitude, longitude,
                                     monday..sunday (0/1), shift_time.

    Returns:
        pd.DataFrame: DataFrame with assigned vehicles and route info, or None on error.
                      Columns: emp_id, name, latitude, longitude, Assigned_Day,
                               Assigned_Shift, Assigned_Vehicle_ID,
                               Route_Distance_km, Route_Duration_min
        str: Status message.
    """
    if employees_df.empty:
        return None, "No employee data found to process."

    all_assignments_records = [] # List to store final records for DataFrame
    days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

    # Iterate through each day
    for day in days:
        day_capitalized = day.capitalize()
        # Filter employees needing a ride on this day (column value is 1)
        day_df = employees_df[employees_df[day] == 1].copy()

        if day_df.empty:
            logging.info(f"No employees need rides on {day_capitalized}.")
            continue

        # Iterate through unique shift times for that day
        for shift_time in day_df['shift_time'].unique():
            # Filter for the specific shift time
            shift_df = day_df[day_df['shift_time'] == shift_time].copy()

            if shift_df.empty:
                continue

            num_employees_shift = len(shift_df)
            logging.info(f"Processing {num_employees_shift} employees for {day_capitalized} at {shift_time}...")

            # Convert DataFrame rows for this shift to list of dictionaries
            # Ensure required keys match those used in helper functions
            employees_list = shift_df.rename(columns={'shift_time': 'shift'})[['emp_id', 'name', 'latitude', 'longitude', 'shift']].to_dict('records')

            # Group employees for this specific day and shift
            vehicle_groups = group_people_for_day_shift(employees_list) # Returns list of (vehicle_id, group_members_list)

            if not vehicle_groups:
                logging.warning(f"No vehicle groups formed for {day_capitalized} at {shift_time}.")
                continue

            # Process each group: calculate route and create records for final DataFrame
            for vehicle_id, group_members in vehicle_groups:
                distance_km, duration_min = calculate_route(group_members)

                # Create a record for each person in the group
                for person in group_members:
                    all_assignments_records.append({
                        'emp_id': person['emp_id'],
                        'name': person['name'],
                        'latitude': person['latitude'],
                        'longitude': person['longitude'],
                        'Assigned_Day': day_capitalized,
                        'Assigned_Shift': shift_time, # Use original shift_time
                        'Assigned_Vehicle_ID': vehicle_id,
                        'Route_Distance_km': distance_km, # Can be None if OSRM fails
                        'Route_Duration_min': duration_min # Can be None if OSRM fails
                    })

    # --- Final DataFrame Creation ---
    if not all_assignments_records:
        return None, "No employees requiring transportation were found across all schedules, or no groups could be formed."

    # Create DataFrame from the collected records
    final_assignments_df = pd.DataFrame(all_assignments_records)

    # Order columns (optional, but good practice)
    output_columns = [
        'emp_id', 'name', 'latitude', 'longitude',
        'Assigned_Day', 'Assigned_Shift', 'Assigned_Vehicle_ID',
        'Route_Distance_km', 'Route_Duration_min'
    ]
    # Reindex to ensure columns exist and are in order, filling missing ones with NaN if necessary
    final_assignments_df = final_assignments_df.reindex(columns=output_columns)

    logging.info(f"Grouping completed. Generated {len(final_assignments_df)} assignment records.")
    return final_assignments_df, "Grouping and routing completed successfully."


def save_assignments_to_excel(assignments_df, filename="optimized_car_assignments.xlsx"):
    """Saves the DataFrame with assignments to an Excel file with separate sheets for each day."""
    if assignments_df is None:
        # Handle case where assignments_df is None explicitly
        logging.warning("No assignment DataFrame provided to save_assignments_to_excel.")
        return None, "Clustering did not produce assignments."
    if assignments_df.empty:
        # Handle case where assignments_df is empty (e.g., only emergency processed and filtered)
        logging.warning("Assignment DataFrame is empty. Creating Excel with only Weekly Analysis.")
        # Fall through to create the file with Weekly Analysis
        pass # Let the process continue to create Weekly Analysis

    try:
        os.makedirs(OUTPUT_FOLDER, exist_ok=True)
        output_path = os.path.join(OUTPUT_FOLDER, filename)

        with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
            days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']
            weekly_stats = {
                'Day': [], 'Total Employees': [], 'Cars Used': [], 'Buses Used': [], 'Total Vehicles': []
            }
            vehicle_colors = {}
            color_index = 0
            colors = [
                'FF0000', '00FF00', '0000FF', 'FFFF00', 'FF00FF', '00FFFF',
                'FFA500', '800080', '008000', '000080'
            ]

            # --- Pass 1: Assign colors --- 
            # Filter out emergencies for color assignment pass
            temp_assignments_df = assignments_df[~assignments_df['Assigned_Shift'].str.contains('Emergency', na=False)]
            if not temp_assignments_df.empty:
                 # Use unique vehicle IDs from the filtered DataFrame
                 all_vehicle_ids = temp_assignments_df['Assigned_Vehicle_ID'].unique()
                 for vehicle_id in sorted(list(all_vehicle_ids)):
                     if vehicle_id not in vehicle_colors:
                         vehicle_colors[vehicle_id] = colors[color_index % len(colors)]
                         color_index += 1
            # --- End Pass 1 ---

            # --- Pass 2: Create sheets structure (if workbook doesn't exist) --- 
            # This step might be redundant as pd.ExcelWriter likely creates the book,
            # but ensures sheets are conceptually present.
            workbook = writer.book 
            existing_sheets = workbook.sheetnames
            for day in days:
                day_capitalized = day.capitalize()
                if day_capitalized not in existing_sheets:
                    workbook.create_sheet(title=day_capitalized)
            if 'Weekly Analysis' not in existing_sheets:
                workbook.create_sheet(title='Weekly Analysis')
            # --- End Pass 2 --- 

            # --- Pass 3: Write data and style --- 
            for day in days:
                day_capitalized = day.capitalize()
                worksheet = writer.sheets[day_capitalized] # Get the sheet object

                # Filter assignments for the current day (including emergencies initially)
                day_assignments_all = assignments_df[assignments_df['Assigned_Day'].str.lower() == day].copy()
                
                # Filter out emergency car requests for stats and daily sheet content
                day_assignments_filtered = day_assignments_all[~day_assignments_all['Assigned_Shift'].str.contains('Emergency', na=False)]
                
                # Calculate stats based on filtered data
                if not day_assignments_filtered.empty:
                    car_count = day_assignments_filtered[day_assignments_filtered['Assigned_Vehicle_ID'].str.startswith('Car')]['Assigned_Vehicle_ID'].nunique()
                    bus_count = day_assignments_filtered[day_assignments_filtered['Assigned_Vehicle_ID'].str.startswith('Bus')]['Assigned_Vehicle_ID'].nunique()
                    total_employees = len(day_assignments_filtered)
                else:
                    car_count = 0
                    bus_count = 0
                    total_employees = 0
                    
                # Append stats to weekly tracker
                weekly_stats['Day'].append(day_capitalized)
                weekly_stats['Total Employees'].append(total_employees)
                weekly_stats['Cars Used'].append(car_count)
                weekly_stats['Buses Used'].append(bus_count)
                weekly_stats['Total Vehicles'].append(car_count + bus_count)
                
                # Create the stats DataFrame for the current day's sheet
                stats_data = {
                    'Metric': ['Total Employees', 'Cars Used', 'Buses Used', 'Total Vehicles'],
                    'Count': [total_employees, car_count, bus_count, car_count + bus_count]
                }
                stats_df = pd.DataFrame(stats_data)
                
                # --- Write Stats to Sheet --- 
                stats_df.to_excel(writer, sheet_name=day_capitalized, startrow=0, index=False)
                
                # --- Write & Style Assignments (only if filtered data exists) ---
                if not day_assignments_filtered.empty:
                    # Write assignments
                    day_assignments_filtered.to_excel(writer, sheet_name=day_capitalized, startrow=len(stats_df) + 2, index=False)
                    
                    # Apply Styling
                    # Apply color highlighting
                    for row_idx, vehicle_id in enumerate(day_assignments_filtered['Assigned_Vehicle_ID'], start=len(stats_df) + 4):
                         # Ensure vehicle_id is valid and has a color assigned
                         if pd.notna(vehicle_id) and vehicle_id in vehicle_colors:
                             fill_color = vehicle_colors[vehicle_id]
                             fill = openpyxl.styles.PatternFill(
                                 start_color=fill_color,
                                 end_color=fill_color,
                                 fill_type='solid'
                             )
                             for col in range(1, len(day_assignments_filtered.columns) + 1):
                                 try:
                                     cell = worksheet.cell(row=row_idx, column=col)
                                     cell.fill = fill
                                 except IndexError:
                                     logging.warning(f"IndexError setting fill for cell ({row_idx}, {col}) on sheet {day_capitalized}. Skipping cell.")
                         # else: # Optional: Log if vehicle_id is NaN or missing color
                             # logging.warning(f"Vehicle ID '{vehicle_id}' missing or has no color assigned on sheet {day_capitalized}.")

                    # Adjust column widths
                    for idx, col_name in enumerate(day_assignments_filtered.columns):
                         try:
                             # Calculate max length safely
                             max_len_col = day_assignments_filtered[col_name].astype(str).apply(len)
                             if not max_len_col.empty:
                                 max_length = max(max_len_col.max(), len(str(col_name)))
                             else:
                                 max_length = len(str(col_name))
                             
                             # Handle potential NaN/inf values from max()
                             if not pd.notna(max_length) or not math.isfinite(max_length):
                                max_length = len(str(col_name)) # Fallback to header length
                                 
                             col_letter = get_column_letter(idx + 1)
                             # Add safety margin and limit max width
                             adjusted_width = min(max(max_length + 2, 8), 50) # Min width 8, Max width 50
                             worksheet.column_dimensions[col_letter].width = adjusted_width
                         except Exception as width_e:
                             logging.warning(f"Error setting width for column '{col_name}' on sheet {day_capitalized}: {width_e}. Skipping column width adjustment.")
                # --- End Write & Styling ---
            # --- End Pass 3 ---

            # --- Create and Write Weekly Analysis Sheet --- 
            weekly_stats_df = pd.DataFrame(weekly_stats)
            # Add total row
            weekly_stats_df.loc['Total'] = [
                'Weekly Total', weekly_stats_df['Total Employees'].sum(),
                weekly_stats_df['Cars Used'].max(), weekly_stats_df['Buses Used'].max(),
                weekly_stats_df['Total Vehicles'].max()
            ]
            # Add emergency vehicle row (assuming 1 fixed emergency car)
            weekly_stats_df.loc['Emergency'] = [
                'Emergency Vehicle', 0, 1, 0, 1
            ]
            weekly_stats_df.to_excel(writer, sheet_name='Weekly Analysis', index=False)
            
            # Style the weekly analysis sheet
            worksheet = writer.sheets['Weekly Analysis']
            # Add borders
            for row in worksheet.iter_rows(min_row=1, max_row=len(weekly_stats_df) + 1):
                 for cell in row:
                     cell.border = openpyxl.styles.Border(
                         left=openpyxl.styles.Side(style='thin'), right=openpyxl.styles.Side(style='thin'),
                         top=openpyxl.styles.Side(style='thin'), bottom=openpyxl.styles.Side(style='thin')
                     )
            # Highlight the emergency vehicle row
            emergency_row_idx = len(weekly_stats_df) + 1 # +1 because header is row 1
            if emergency_row_idx <= worksheet.max_row: # Ensure row index is valid
                 for cell in worksheet[emergency_row_idx]:
                     cell.fill = openpyxl.styles.PatternFill(start_color='FF0000', end_color='FF0000', fill_type='solid')
                     cell.font = openpyxl.styles.Font(color='FFFFFF')
            # --- End Weekly Analysis --- 
                
        # End of 'with pd.ExcelWriter(...)'
        logging.info(f"Assignments saved successfully to {output_path}")
        return output_path, "Assignments saved successfully to Excel with separate sheets for each day and weekly analysis."
    
    except Exception as e:
        logging.error(f"Error saving assignments to Excel: {e}", exc_info=True) # Add traceback
        return None, f"Failed to save assignments to Excel: {e}"


# Example Usage (for testing clustering.py directly)
if __name__ == '__main__':
    logging.info("Testing clustering module directly...")
    # Create a dummy DataFrame similar to what the DB query would return
    data = {
        'id': [1, 2, 3, 4, 5, 6],
        'emp_id': ['E001', 'E002', 'E003', 'E004', 'E005', 'E006'],
        'name': ['Alice', 'Bob', 'Charlie', 'David', 'Eve', 'Frank'],
        # Coordinates around New Cairo / Terminal Location for testing radius
        'latitude': [30.076, 30.074, 30.078, 30.03, 30.032, 30.028],
        'longitude': [31.021, 31.023, 31.019, 31.45, 31.455, 31.448],
        'monday': [1, 1, 1, 0, 0, 0],
        'tuesday': [0, 0, 0, 1, 1, 1],
        'wednesday': [1, 0, 1, 0, 1, 0],
        'thursday': [0, 1, 0, 1, 0, 1],
        'friday': [1, 1, 1, 1, 1, 1],
        'saturday': [0, 0, 0, 0, 0, 0],
        'sunday': [0, 0, 0, 0, 0, 0],
        'shift_time': ['9:00 AM', '9:00 AM', '9:00 AM', '5:00 PM', '5:00 PM', '5:00 PM']
    }
    test_df = pd.DataFrame(data)

    # Add one more person for a different shift on Friday
    test_df.loc[len(test_df)] = [7, 'E007', 'Grace', 30.075, 31.022, 0,0,0,0,1,0,0, '1:00 PM']


    logging.info("Running assign_cars with test data...")
    assignments, message = assign_cars(test_df)

    print("\n--- Assign Cars Result ---")
    print(message)
    if assignments is not None:
        print(assignments.to_string()) # Print full dataframe

        # Test saving
        print("\n--- Saving Test Results ---")
        save_path, save_msg = save_assignments_to_excel(assignments, "test_assignments.xlsx")
        print(save_msg)
        if save_path:
            print(f"File saved at: {os.path.abspath(save_path)}")
    else:
        print("No assignments generated.")