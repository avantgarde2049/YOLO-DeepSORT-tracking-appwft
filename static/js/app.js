// Object Tracking System Frontend JavaScript

let currentTaskId = null;
let statusCheckInterval = null;

// Initialize the application
document.addEventListener('DOMContentLoaded', function() {
    setupEventListeners();
    setupDragAndDrop();
});

function setupEventListeners() {
    // File input change event
    document.getElementById('fileInput').addEventListener('change', handleFileSelect);
    
    // Upload area click event
    document.getElementById('upload-area').addEventListener('click', function() {
        document.getElementById('fileInput').click();
    });
}

function setupDragAndDrop() {
    const uploadArea = document.getElementById('upload-area');
    
    // Prevent default drag behaviors
    ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
        uploadArea.addEventListener(eventName, preventDefaults, false);
        document.body.addEventListener(eventName, preventDefaults, false);
    });
    
    // Highlight drop area when item is dragged over it
    ['dragenter', 'dragover'].forEach(eventName => {
        uploadArea.addEventListener(eventName, highlight, false);
    });
    
    ['dragleave', 'drop'].forEach(eventName => {
        uploadArea.addEventListener(eventName, unhighlight, false);
    });
    
    // Handle dropped files
    uploadArea.addEventListener('drop', handleDrop, false);
}

function preventDefaults(e) {
    e.preventDefault();
    e.stopPropagation();
}

function highlight(e) {
    document.getElementById('upload-area').classList.add('dragover');
}

function unhighlight(e) {
    document.getElementById('upload-area').classList.remove('dragover');
}

function handleDrop(e) {
    const dt = e.dataTransfer;
    const files = dt.files;
    
    if (files.length > 0) {
        const file = files[0];
        if (isValidFile(file)) {
            displayFileInfo(file);
        } else {
            showAlert('Please select a valid video file (MP4, AVI, MOV, MKV, WMV)', 'danger');
        }
    }
}

function handleFileSelect(e) {
    const file = e.target.files[0];
    if (file && isValidFile(file)) {
        displayFileInfo(file);
    } else if (file) {
        showAlert('Please select a valid video file (MP4, AVI, MOV, MKV, WMV)', 'danger');
    }
}

function isValidFile(file) {
    const allowedTypes = ['video/mp4', 'video/avi', 'video/mov', 'video/quicktime', 'video/x-msvideo', 'video/x-matroska'];
    const allowedExtensions = ['.mp4', '.avi', '.mov', '.mkv', '.wmv'];
    const fileName = file.name.toLowerCase();
    
    return allowedTypes.includes(file.type) || 
           allowedExtensions.some(ext => fileName.endsWith(ext));
}

function displayFileInfo(file) {
    document.getElementById('filename').textContent = file.name;
    document.getElementById('filesize').textContent = formatFileSize(file.size);
    document.getElementById('file-info').style.display = 'block';
    
    // Store file for upload
    window.selectedFile = file;
    
    // Add animation
    document.getElementById('file-info').classList.add('fade-in');
}

function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
}

function uploadFile() {
    if (!window.selectedFile) {
        showAlert('Please select a file first', 'warning');
        return;
    }
    
    const formData = new FormData();
    formData.append('file', window.selectedFile);
    
    // Show progress card
    document.getElementById('progress-card').style.display = 'block';
    document.getElementById('progress-card').classList.add('slide-up');
    
    // Reset progress
    updateProgress(0, 'Uploading file...');
    
    fetch('/upload', {
        method: 'POST',
        body: formData
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            currentTaskId = data.task_id;
            showAlert(data.message, 'success');
            startStatusPolling();
        } else {
            showAlert(data.message || 'Upload failed', 'danger');
            hideProgressCard();
        }
    })
    .catch(error => {
        console.error('Upload error:', error);
        showAlert('Upload failed. Please try again.', 'danger');
        hideProgressCard();
    });
}

function startStatusPolling() {
    if (statusCheckInterval) {
        clearInterval(statusCheckInterval);
    }
    
    statusCheckInterval = setInterval(() => {
        if (currentTaskId) {
            checkStatus(currentTaskId);
        }
    }, 2000); // Check every 2 seconds
}

function checkStatus(taskId) {
    fetch(`/status/${taskId}`)
    .then(response => response.json())
    .then(data => {
        updateProgress(data.progress, data.message);
        
        if (data.status === 'completed') {
            clearInterval(statusCheckInterval);
            showDownloadButton(taskId);
            showAlert('Video processing completed successfully!', 'success');
        } else if (data.status === 'error') {
            clearInterval(statusCheckInterval);
            showAlert(`Processing failed: ${data.message}`, 'danger');
            hideProgressCard();
        }
    })
    .catch(error => {
        console.error('Status check error:', error);
    });
}

function updateProgress(progress, message) {
    const progressBar = document.getElementById('progress-bar');
    const statusMessage = document.getElementById('status-message');
    
    progressBar.style.width = `${progress}%`;
    progressBar.textContent = `${progress}%`;
    statusMessage.textContent = message;
    
    // Update progress bar color based on progress
    if (progress === 100) {
        progressBar.classList.remove('progress-bar-animated');
        progressBar.style.background = 'linear-gradient(45deg, #28a745, #20c997)';
    }
}

function showDownloadButton(taskId) {
    const downloadSection = document.getElementById('download-section');
    const downloadBtn = document.getElementById('download-btn');
    
    downloadBtn.onclick = () => downloadFile(taskId);
    downloadSection.style.display = 'block';
    downloadSection.classList.add('fade-in');
}

function downloadFile(taskId) {
    // Create download link
    const link = document.createElement('a');
    link.href = `/download/${taskId}`;
    link.download = 'processed_video.mp4';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    
    showAlert('Download started!', 'info');
}

function hideProgressCard() {
    setTimeout(() => {
        document.getElementById('progress-card').style.display = 'none';
    }, 2000);
}

function showAlert(message, type = 'info') {
    // Remove existing alerts
    const existingAlerts = document.querySelectorAll('.alert-dismissible');
    existingAlerts.forEach(alert => alert.remove());
    
    // Create new alert
    const alertDiv = document.createElement('div');
    alertDiv.className = `alert alert-${type} alert-dismissible fade show position-fixed`;
    alertDiv.style.cssText = 'top: 20px; right: 20px; z-index: 1050; max-width: 300px;';
    
    alertDiv.innerHTML = `
        <strong>${getAlertIcon(type)}</strong> ${message}
        <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
    `;
    
    document.body.appendChild(alertDiv);
    
    // Auto dismiss after 5 seconds
    setTimeout(() => {
        if (alertDiv.parentNode) {
            alertDiv.classList.remove('show');
            setTimeout(() => alertDiv.remove(), 300);
        }
    }, 5000);
}

function getAlertIcon(type) {
    const icons = {
        'success': '<i class="fas fa-check-circle"></i>',
        'danger': '<i class="fas fa-exclamation-triangle"></i>',
        'warning': '<i class="fas fa-exclamation-circle"></i>',
        'info': '<i class="fas fa-info-circle"></i>'
    };
    return icons[type] || icons['info'];
}

function checkHealth() {
    const modal = new bootstrap.Modal(document.getElementById('statusModal'));
    const statusBody = document.getElementById('status-body');
    
    modal.show();
    
    // Reset modal content
    statusBody.innerHTML = `
        <div class="text-center">
            <i class="fas fa-spinner fa-spin fa-2x"></i>
            <p class="mt-2">Checking system status...</p>
        </div>
    `;
    
    fetch('/health')
    .then(response => response.json())
    .then(data => {
        let statusClass = 'success';
        let statusIcon = 'fas fa-check-circle';
        
        if (data.status !== 'healthy') {
            statusClass = 'danger';
            statusIcon = 'fas fa-times-circle';
        }
        
        statusBody.innerHTML = `
            <div class="alert alert-${statusClass}">
                <h5><i class="${statusIcon}"></i> System Status: ${data.status.toUpperCase()}</h5>
            </div>
            <div class="row">
                <div class="col-6">
                    <strong>Model Status:</strong>
                </div>
                <div class="col-6">
                    <span class="badge bg-${data.model_loaded ? 'success' : 'danger'}">
                        ${data.model_loaded ? 'Loaded' : 'Not Found'}
                    </span>
                </div>
            </div>
            <div class="row mt-2">
                <div class="col-6">
                    <strong>Config Status:</strong>
                </div>
                <div class="col-6">
                    <span class="badge bg-${data.config_loaded ? 'success' : 'danger'}">
                        ${data.config_loaded ? 'Loaded' : 'Not Found'}
                    </span>
                </div>
            </div>
            <div class="row mt-2">
                <div class="col-6">
                    <strong>Last Check:</strong>
                </div>
                <div class="col-6">
                    <small class="text-muted">${new Date(data.timestamp).toLocaleString()}</small>
                </div>
            </div>
            ${data.error ? `
                <div class="alert alert-danger mt-3">
                    <strong>Error:</strong> ${data.error}
                </div>
            ` : ''}
        `;
    })
    .catch(error => {
        statusBody.innerHTML = `
            <div class="alert alert-danger">
                <h5><i class="fas fa-times-circle"></i> System Status: UNREACHABLE</h5>
                <p class="mb-0">Failed to connect to the server.</p>
                <small>Error: ${error.message}</small>
            </div>
        `;
    });
}

// Utility function to reset the form
function resetForm() {
    document.getElementById('fileInput').value = '';
    document.getElementById('file-info').style.display = 'none';
    document.getElementById('progress-card').style.display = 'none';
    window.selectedFile = null;
    currentTaskId = null;
    
    if (statusCheckInterval) {
        clearInterval(statusCheckInterval);
        statusCheckInterval = null;
    }
}

// Add keyboard shortcuts
document.addEventListener('keydown', function(e) {
    // Ctrl/Cmd + U for upload
    if ((e.ctrlKey || e.metaKey) && e.key === 'u') {
        e.preventDefault();
        document.getElementById('fileInput').click();
    }
    
    // Escape to reset form
    if (e.key === 'Escape') {
        resetForm();
    }
});

// Handle page visibility change
document.addEventListener('visibilitychange', function() {
    if (document.hidden && statusCheckInterval) {
        // Page is hidden, reduce polling frequency
        clearInterval(statusCheckInterval);
        statusCheckInterval = setInterval(() => {
            if (currentTaskId) {
                checkStatus(currentTaskId);
            }
        }, 10000); // Check every 10 seconds when hidden
    } else if (!document.hidden && currentTaskId && statusCheckInterval) {
        // Page is visible again, resume normal polling
        clearInterval(statusCheckInterval);
        startStatusPolling();
    }
});