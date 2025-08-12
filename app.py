import os
import cv2
import numpy as np
from flask import Flask, render_template, request, redirect, url_for, send_from_directory, jsonify
from werkzeug.utils import secure_filename
from model import SimpleTracker, draw_dashed_rect, draw_velocity_arrow, get_speed_color
from ultralytics import YOLO
from collections import defaultdict
import random
import math
import time
import threading

app = Flask(__name__)

# Configuration
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'outputs'
ALLOWED_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['OUTPUT_FOLDER'] = OUTPUT_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 100 * 1024 * 1024  # 100MB limit

# Progress tracking
processing_status = {
    'current': 0,
    'total': 1,
    'message': '',
    'filename': '',
    'complete': False,
    'error': None
}

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Load YOLO model
model = YOLO("yolov8n.pt")


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def process_video_task(input_path, output_path):
    global processing_status
    try:
        processing_status.update({
            'current': 0,
            'complete': False,
            'error': None,
            'message': 'Starting video processing'
        })

        # Initialize tracker for this processing task
        tracker = SimpleTracker(max_disappeared=30, max_distance=80)
        track_history = defaultdict(list)
        colors = [(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)) for _ in range(100)]

        cap = cv2.VideoCapture(input_path)
        if not cap.isOpened():
            raise ValueError("Could not open video file")

        # Get video properties
        frame_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        frame_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        processing_status['total'] = total_frames
        processing_status['message'] = f'Processing {total_frames} frames'

        # Initialize video writer
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_path, fourcc, fps, (frame_width, frame_height))

        frame_count = 0
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break

            # Update progress
            processing_status['current'] = frame_count
            processing_status['message'] = f'Processing frame {frame_count}/{total_frames}'

            # Perform detection
            results = model.predict(frame, conf=0.5)

            # Prepare detections for tracker
            detections = []
            for result in results:
                for box in result.boxes:
                    x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                    conf = float(box.conf[0])
                    cls_id = int(box.cls[0])
                    detections.append(((x1, y1, x2, y2), conf, cls_id))

            # Update tracker
            tracked_objects = tracker.update(detections)

            # Visualize results
            for obj_id, obj in tracked_objects.items():
                bbox = obj['bbox']
                centroid = obj['centroid']
                velocity = obj['velocity']
                speed = obj['speed']
                class_id = obj['class_id']
                confidence = obj['confidence']

                # Draw bounding box
                color = colors[obj_id % len(colors)]
                x1, y1, x2, y2 = bbox
                draw_dashed_rect(frame, (x1, y1), (x2, y2), color, thickness=2, dash_length=10)

                # Draw velocity arrow
                draw_velocity_arrow(frame, centroid, velocity, color, scale=5)

                # Draw label with speed
                label = f"ID:{obj_id} {model.names[class_id]} {confidence:.2f} Speed:{speed:.1f}"
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(frame, label, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

                # Store tracking history
                track_history[obj_id].append(centroid)
                if len(track_history[obj_id]) > 30:
                    track_history[obj_id].pop(0)

                # Draw track
                points = np.array(track_history[obj_id], dtype=np.int32).reshape((-1, 1, 2))
                cv2.polylines(frame, [points], isClosed=False, color=color, thickness=2)

            out.write(frame)
            frame_count += 1

        cap.release()
        out.release()

        processing_status.update({
            'complete': True,
            'message': f'Successfully processed {frame_count} frames',
            'filename': os.path.basename(output_path)
        })

    except Exception as e:
        processing_status['error'] = str(e)
        processing_status['message'] = f'Error: {str(e)}'
        if os.path.exists(output_path):
            os.remove(output_path)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload_file():
    global processing_status

    if 'file' not in request.files:
        return redirect(request.url)

    file = request.files['file']
    if file.filename == '':
        return redirect(request.url)

    if file and allowed_file(file.filename):
        # Reset processing status
        processing_status = {
            'current': 0,
            'total': 1,
            'message': 'Starting upload',
            'filename': '',
            'complete': False,
            'error': None
        }

        filename = secure_filename(file.filename)
        input_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        output_filename = f"processed_{filename}"
        output_path = os.path.join(app.config['OUTPUT_FOLDER'], output_filename)

        # Clear any existing files
        for f in os.listdir(app.config['UPLOAD_FOLDER']):
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], f))
        for f in os.listdir(app.config['OUTPUT_FOLDER']):
            os.remove(os.path.join(app.config['OUTPUT_FOLDER'], f))

        # Save the file
        file.save(input_path)
        processing_status['message'] = 'File uploaded, starting processing'
        processing_status['filename'] = output_filename

        # Start processing in background thread
        thread = threading.Thread(target=process_video_task, args=(input_path, output_path))
        thread.start()

        return jsonify({'status': 'processing', 'filename': output_filename})

    return jsonify({'status': 'error', 'message': 'Invalid file type'})


@app.route('/progress')
def progress():
    return jsonify(processing_status)


@app.route('/download/<filename>')
def download_file(filename):
    if processing_status.get('complete', False) and processing_status.get('filename', '') == filename:
        return send_from_directory(app.config['OUTPUT_FOLDER'], filename, as_attachment=True)
    return redirect(url_for('index'))


if __name__ == '__main__':
    app.run(debug=True, threaded=True)