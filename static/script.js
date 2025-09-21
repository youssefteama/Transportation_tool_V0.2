// static/script.js
document.addEventListener('DOMContentLoaded', () => {

    const requestForm = document.getElementById('request-car-form');
    const cancelForm = document.getElementById('cancel-car-form');
    const runClusteringButton = document.getElementById('run-clustering-button');
    const clusteringStatusDiv = document.getElementById('clustering-status');
    const downloadLinkContainer = document.getElementById('download-link-container');
    const flashMessagesDiv = document.getElementById('flash-messages'); // To add dynamic messages

    // --- Helper function to display messages ---
    function displayStatusMessage(message, type = 'info', isFlash = false) {
        const targetDiv = isFlash ? flashMessagesDiv : clusteringStatusDiv;
        const messageDiv = document.createElement('div');
        messageDiv.className = `flash ${type}`; // Use flash styling
        messageDiv.textContent = message;

        if (isFlash) {
            // Add to main flash area
            targetDiv.appendChild(messageDiv);
            // Optional: auto-remove flash messages after some time
            setTimeout(() => messageDiv.remove(), 5000);
        } else {
            // Replace content in clustering status area
             targetDiv.innerHTML = ''; // Clear previous status
             targetDiv.appendChild(messageDiv);
             targetDiv.className = type; // Also set class on container for potential styling
        }
         downloadLinkContainer.innerHTML = ''; // Clear previous download links
    }


    // --- Handle Request Car Form ---
    requestForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        
        // Get form data
        const empId = document.getElementById('req-emp-id').value;
        const location = document.getElementById('req-location').value;
        const shiftTime = document.getElementById('req-shift-time').value;
        
        // Get selected days
        const dayCheckboxes = document.querySelectorAll('#request-car-form input[name="days"]:checked');
        const days = Array.from(dayCheckboxes).map(cb => cb.value);
        
        // Validate form
        if (!empId || !location || !shiftTime || days.length === 0) {
            displayStatusMessage('Please fill in all required fields and select at least one day', 'error', true);
            return;
        }
        
        // Special handling for emergency car requests
        if (shiftTime === 'Emergency Car (NOW)') {
            const confirmEmergency = confirm('You are requesting an EMERGENCY car. This will be processed immediately. Continue?');
            if (!confirmEmergency) {
                return;
            }
            
            // For emergency requests, we'll only use today's date
            const today = new Date();
            const dayOfWeek = today.toLocaleDateString('en-US', { weekday: 'lowercase' });
            
            // Override the days array to only include today
            days.length = 0;
            days.push(dayOfWeek);
            
            displayStatusMessage('Processing emergency car request...', 'info', true);
            
            try {
                // Send emergency request to a different endpoint
                const response = await fetch('/emergency_car_request', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        emp_id: empId,
                        location: location,
                        day: dayOfWeek,
                        shift_time: shiftTime
                    }),
                });
                
                const result = await response.json();
                
                if (response.ok) {
                    displayStatusMessage('Emergency car request sent successfully! A driver will contact you shortly.', 'success', true);
                    requestForm.reset();
                } else {
                    displayStatusMessage(`Error: ${result.message || 'Failed to submit emergency request'}`, 'error', true);
                }
            } catch (error) {
                console.error('Error:', error);
                displayStatusMessage('An error occurred while submitting the emergency request', 'error', true);
            }
            
            return; // Exit the function after handling emergency request
        }
        
        try {
            const response = await fetch('/request_car', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({
                    emp_id: empId,
                    location: location,
                    days: days,
                    shift_time: shiftTime
                }),
            });
            
            const result = await response.json();
            
            if (response.ok) {
                if (result.status === 'success') {
                    displayStatusMessage('Car request submitted successfully!', 'success', true);
                    requestForm.reset();
                } else if (result.status === 'partial_success') {
                    displayStatusMessage(`Partially successful: ${result.message}`, 'warning', true);
                    requestForm.reset();
                } else {
                    displayStatusMessage(`Error: ${result.message}`, 'error', true);
                }
            } else {
                displayStatusMessage(`Error: ${result.message || 'Failed to submit request'}`, 'error', true);
            }
        } catch (error) {
            console.error('Error:', error);
            displayStatusMessage('An error occurred while submitting the request', 'error', true);
        }
    });

    // --- Handle Cancel Car Form ---
    cancelForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        
        // Get all form data
        const empId = document.getElementById('cancel-emp-id').value.trim();
        const shiftTime = document.getElementById('cancel-shift-time').value.trim();
        
        // Get selected days
        const selectedDays = Array.from(document.querySelectorAll('#cancel-car-form input[name="days"]:checked'))
            .map(checkbox => checkbox.value);
        
        // Validate all required fields
        if (!empId) {
            displayStatusMessage('Please enter an Employee ID.', 'error', true);
            return;
        }
        
        if (selectedDays.length === 0) {
            displayStatusMessage('Please select at least one day.', 'error', true);
            return;
        }
        
        if (!shiftTime) {
            displayStatusMessage('Please enter a shift time.', 'error', true);
            return;
        }

        // Create the data object with all form fields
        const data = {
            emp_id: empId,
            days: selectedDays,
            shift_time: shiftTime
        };

        displayStatusMessage('Processing cancellation...', 'processing', true);

        try {
            const response = await fetch('/cancel_car', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            const result = await response.json();

            if (response.ok) {
                if (result.status === 'success') {
                    displayStatusMessage(result.message || 'Car cancelled successfully!', 'success', true);
                    cancelForm.reset(); // Clear form on success
                } else if (result.status === 'partial_success') {
                    displayStatusMessage(result.message, 'warning', true);
                    cancelForm.reset(); // Clear form on partial success
                } else {
                    displayStatusMessage(`Error: ${result.message || 'Failed to cancel car.'}`, 'error', true);
                }
            } else {
                displayStatusMessage(`Error: ${result.message || 'Failed to cancel car.'}`, 'error', true);
            }
        } catch (error) {
            console.error("Cancel Car Error:", error);
            displayStatusMessage(`Network or server error: ${error}`, 'error', true);
        }
    });

    // --- Handle Run Clustering Button ---
    runClusteringButton.addEventListener('click', async () => {
        displayStatusMessage('Running clustering algorithm...', 'processing'); // Use status area
        runClusteringButton.disabled = true; // Prevent multiple clicks

        try {
            const response = await fetch('/run_clustering', { method: 'POST' }); // Changed to POST
            const result = await response.json();

            if (response.ok && result.status === 'success') {
                 displayStatusMessage(result.message || 'Clustering complete. Preparing download link...', 'success');
                 // Create download link
                 const downloadLink = document.createElement('a');
                 downloadLink.href = result.download_url;
                 downloadLink.textContent = 'Download Optimized Assignments (.xlsx)';
                 downloadLink.className = 'download-button'; // Apply styling
                 // downloadLink.setAttribute('download', ''); // Optional: suggest filename
                 downloadLinkContainer.innerHTML = ''; // Clear previous links
                 downloadLinkContainer.appendChild(downloadLink);

             } else if (result.status === 'warning') {
                 displayStatusMessage(result.message || 'Clustering finished with warnings.', 'warning');
             }
             else {
                displayStatusMessage(`Error: ${result.message || 'Clustering failed.'}`, 'error');
            }
        } catch (error) {
            console.error("Run Clustering Error:", error);
            displayStatusMessage(`Network or server error during clustering: ${error}`, 'error');
        } finally {
             runClusteringButton.disabled = false; // Re-enable button
        }
    });

    // Add visual indicator for emergency option when dropdown is opened
    document.getElementById('req-shift-time').addEventListener('focus', function() {
        const emergencyOption = this.querySelector('option[value="Emergency Car (NOW)"]');
        if (emergencyOption) {
            emergencyOption.style.backgroundColor = '#fff3cd';
            emergencyOption.style.color = '#856404';
            emergencyOption.style.fontWeight = 'bold';
        }
    });

    document.getElementById('cancel-shift-time').addEventListener('focus', function() {
        const emergencyOption = this.querySelector('option[value="Emergency Car (NOW)"]');
        if (emergencyOption) {
            emergencyOption.style.backgroundColor = '#fff3cd';
            emergencyOption.style.color = '#856404';
            emergencyOption.style.fontWeight = 'bold';
        }
    });

    // Clear flash messages on load if they exist from server-side redirect
    // (Already handled by the timeout above for dynamic messages)

});