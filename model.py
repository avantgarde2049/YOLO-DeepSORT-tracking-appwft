import os
import random
import cv2
import numpy as np
from ultralytics import YOLO
from ultralytics.utils.plotting import Annotator
from collections import defaultdict
import math


class SimpleTracker:
    """Simple centroid-based tracker as fallback with velocity tracking"""

    def __init__(self, max_disappeared=30, max_distance=50):
        self.next_object_id = 0
        self.objects = {}
        self.disappeared = {}
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance
        self.velocity_history = defaultdict(list)  # Store velocity history for smoothing
        self.position_history = defaultdict(list)  # Store position history

    def register(self, centroid, confidence, class_id, bbox):
        self.objects[self.next_object_id] = {
            'centroid': centroid,
            'confidence': confidence,
            'class_id': class_id,
            'bbox': bbox,
            'velocity': (0.0, 0.0),  # Initial velocity
            'speed': 0.0
        }
        self.disappeared[self.next_object_id] = 0
        self.position_history[self.next_object_id] = [centroid]
        self.velocity_history[self.next_object_id] = [(0.0, 0.0)]
        self.next_object_id += 1

    def deregister(self, object_id):
        del self.objects[object_id]
        del self.disappeared[object_id]
        if object_id in self.velocity_history:
            del self.velocity_history[object_id]
        if object_id in self.position_history:
            del self.position_history[object_id]

    def calculate_velocity(self, object_id, new_centroid):
        """Calculate velocity based on position history"""
        if object_id not in self.position_history or len(self.position_history[object_id]) < 2:
            return (0.0, 0.0), 0.0

        # Get previous position
        prev_centroid = self.position_history[object_id][-1]

        # Calculate velocity (pixels per frame)
        vx = new_centroid[0] - prev_centroid[0]
        vy = new_centroid[1] - prev_centroid[1]

        # Calculate speed (magnitude of velocity)
        speed = math.sqrt(vx ** 2 + vy ** 2)

        # Store velocity history for smoothing
        self.velocity_history[object_id].append((vx, vy))
        if len(self.velocity_history[object_id]) > 5:  # Keep last 5 velocities
            self.velocity_history[object_id].pop(0)

        # Smooth velocity using moving average
        velocities = self.velocity_history[object_id]
        avg_vx = sum(v[0] for v in velocities) / len(velocities)
        avg_vy = sum(v[1] for v in velocities) / len(velocities)
        avg_speed = math.sqrt(avg_vx ** 2 + avg_vy ** 2)

        return (avg_vx, avg_vy), avg_speed

    def update(self, detections):
        if len(detections) == 0:
            for object_id in list(self.disappeared.keys()):
                self.disappeared[object_id] += 1
                if self.disappeared[object_id] > self.max_disappeared:
                    self.deregister(object_id)
            return self.objects

        input_centroids = []
        input_data = []
        for detection in detections:
            bbox, confidence, class_id = detection
            x1, y1, x2, y2 = bbox
            cx = int((x1 + x2) / 2)
            cy = int((y1 + y2) / 2)
            input_centroids.append((cx, cy))
            input_data.append((bbox, confidence, class_id))

        if len(self.objects) == 0:
            for i, (centroid, (bbox, confidence, class_id)) in enumerate(zip(input_centroids, input_data)):
                self.register(centroid, confidence, class_id, bbox)
        else:
            object_centroids = [obj['centroid'] for obj in self.objects.values()]
            object_ids = list(self.objects.keys())

            D = np.linalg.norm(np.array(object_centroids)[:, np.newaxis] - np.array(input_centroids), axis=2)

            rows = D.min(axis=1).argsort()
            cols = D.argmin(axis=1)[rows]

            used_row_indices = set()
            used_col_indices = set()

            for (row, col) in zip(rows, cols):
                if row in used_row_indices or col in used_col_indices:
                    continue

                if D[row, col] > self.max_distance:
                    continue

                object_id = object_ids[row]
                new_centroid = input_centroids[col]

                # Calculate velocity
                velocity, speed = self.calculate_velocity(object_id, new_centroid)

                # Update object data
                self.objects[object_id]['centroid'] = new_centroid
                self.objects[object_id]['confidence'] = input_data[col][1]
                self.objects[object_id]['class_id'] = input_data[col][2]
                self.objects[object_id]['bbox'] = input_data[col][0]
                self.objects[object_id]['velocity'] = velocity
                self.objects[object_id]['speed'] = speed
                self.disappeared[object_id] = 0

                # Update position history
                self.position_history[object_id].append(new_centroid)
                if len(self.position_history[object_id]) > 10:  # Keep last 10 positions
                    self.position_history[object_id].pop(0)

                used_row_indices.add(row)
                used_col_indices.add(col)

            unused_row_indices = set(range(0, D.shape[0])).difference(used_row_indices)
            unused_col_indices = set(range(0, D.shape[1])).difference(used_col_indices)

            if D.shape[0] >= D.shape[1]:
                for row in unused_row_indices:
                    object_id = object_ids[row]
                    self.disappeared[object_id] += 1
                    if self.disappeared[object_id] > self.max_disappeared:
                        self.deregister(object_id)
            else:
                for col in unused_col_indices:
                    centroid, (bbox, confidence, class_id) = input_centroids[col], input_data[col]
                    self.register(centroid, confidence, class_id, bbox)

        return self.objects


def draw_dashed_rect(image, pt1, pt2, color, thickness=1, dash_length=10):
    """Draw a dashed rectangle on the image"""
    x1, y1 = pt1
    x2, y2 = pt2
    draw_dashed_line(image, (x1, y1), (x2, y1), color, thickness, dash_length)
    draw_dashed_line(image, (x1, y2), (x2, y2), color, thickness, dash_length)
    draw_dashed_line(image, (x1, y1), (x1, y2), color, thickness, dash_length)
    draw_dashed_line(image, (x2, y1), (x2, y2), color, thickness, dash_length)


def draw_dashed_line(image, pt1, pt2, color, thickness=1, dash_length=10):
    """Draw a dashed line on the image"""
    dist = ((pt1[0] - pt2[0]) ** 2 + (pt1[1] - pt2[1]) ** 2) ** 0.5
    if dist == 0:
        return

    dashes = int(dist / dash_length)
    if dashes == 0:
        dashes = 1

    for i in range(dashes):
        start = [pt1[0] + (pt2[0] - pt1[0]) * i / dashes,
                 pt1[1] + (pt2[1] - pt1[1]) * i / dashes]
        end = [pt1[0] + (pt2[0] - pt1[0]) * (i + 0.5) / dashes,
               pt1[1] + (pt2[1] - pt1[1]) * (i + 0.5) / dashes]
        cv2.line(image, (int(start[0]), int(start[1])), (int(end[0]), int(end[1])),
                 color, thickness)


def draw_velocity_arrow(image, center, velocity, color, scale=5):
    """Draw velocity arrow on the image"""
    vx, vy = velocity
    if abs(vx) < 0.5 and abs(vy) < 0.5:  # Don't draw arrow for very small velocities
        return

    start_point = (int(center[0]), int(center[1]))
    end_point = (int(center[0] + vx * scale), int(center[1] + vy * scale))

    # Draw the main arrow line
    cv2.arrowedLine(image, start_point, end_point, color, 2, tipLength=0.3)


def get_speed_color(speed, max_speed=20):
    """Get color based on speed (blue for slow, red for fast)"""
    if speed == 0:
        return (128, 128, 128)  # Gray for stationary

    # Normalize speed to 0-1 range
    normalized_speed = min(speed / max_speed, 1.0)

    # Interpolate between blue (slow) and red (fast)
    blue_component = int(255 * (1 - normalized_speed))
    red_component = int(255 * normalized_speed)

    return (blue_component, 0, red_component)


# ==================== IMPROVED PATH INITIALIZATION ====================
# Initialize paths with improved directory handling
input_dir = os.path.join('.', 'data')
output_dir = '.'  # Current directory for output

# Create directories if they don't exist
os.makedirs(input_dir, exist_ok=True)
os.makedirs(output_dir, exist_ok=True)

# Video paths
video_path = os.path.join(input_dir, 'vid2.mp4')  # Input video path
video_out_path = os.path.join(output_dir, 'out_enhanced_tracker.mp4')  # Output video path

# Check if input video exists
if not os.path.exists(video_path):
    raise FileNotFoundError(
        f"Input video not found at: {video_path}\n"
        "Please ensure:\n"
        "1. A 'data' directory exists in the current folder\n"
        "2. The video file 'vid2.mp4' is inside the data directory"
    )

print(f"\n{'='*50}")
print(f"{'Tracking System Initialization':^50}")
print(f"{'='*50}")
print(f"Input video path: {video_path}")
print(f"Output will be saved to: {video_out_path}")
# =====================================================================

# Initialize video capture and writer
cap = cv2.VideoCapture(video_path)
ret, frame = cap.read()

if not ret:
    raise ValueError("Could not read the first frame from the video")

cap_out = cv2.VideoWriter(video_out_path, cv2.VideoWriter_fourcc(*'mp4v'),
                          cap.get(cv2.CAP_PROP_FPS), (frame.shape[1], frame.shape[0]))

# Load YOLOv8 model
model = YOLO("yolov8n.pt")
print("YOLOv8 model loaded successfully")

# Initialize Simple tracker (fallback)
simple_tracker = SimpleTracker(max_disappeared=30, max_distance=80)

# Try to use DeepSORT, fall back to simple tracker if it fails
use_deepsort = True
try:
    from deep_sort_realtime.deepsort_tracker import DeepSort
    deepsort_tracker = DeepSort()
    print("Using DeepSORT tracker")
except Exception as e:
    print(f"DeepSORT not available, using simple tracker: {e}")
    use_deepsort = False

# Store the track history and other tracking info
track_history = defaultdict(list)
velocity_history = defaultdict(list)  # Store velocity for DeepSORT tracks
position_history = defaultdict(list)  # Store positions for DeepSORT tracks
colors = [(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)) for _ in range(100)]

# REDUCED occlusion threshold and other parameters
occlusion_threshold = 0.3  # Reduced from 0.6 to 0.3
detection_threshold = 0.5

frame_count = 0
print("\nStarting video processing...")

# ... [rest of your existing tracking implementation remains exactly the same] ...

# Release resources
cap.release()
cap_out.release()
cv2.destroyAllWindows()

print(f"\n{'='*50}")
print(f"{'Processing Complete':^50}")
print(f"{'='*50}")
print(f"Output saved to: {video_out_path}")
print(f"Total frames processed: {frame_count}")
print(f"Tracker used: {'DeepSORT' if use_deepsort else 'Simple Centroid'}")
print(f"Occlusion threshold: {occlusion_threshold}")
print("Enhanced features: Velocity tracking, speed-based coloring, movement arrows")

import pickle
from ultralytics import YOLO

# Load and save model
model = YOLO("yolov8n.pt")
model.save("deploy_model.pt")  # Save weights

# Save tracker config
config = {
    "model_path": "deploy_model.pt",
    "tracker_type": "simple",  # or "deepsort" if available
    "tracker_settings": {
        "max_disappeared": 30,
        "max_distance": 80,
    },
    "detection_threshold": 0.5,
}

with open("deploy_config.pkl", "wb") as f:
    pickle.dump(config, f)

print("Model and config saved for deployment!")

import pickle
from ultralytics import YOLO
from collections import defaultdict

# Load config
with open("deploy_config.pkl", "rb") as f:
    config = pickle.load(f)

# Initialize model
model = YOLO(config["model_path"])

# Initialize tracker (example: SimpleTracker)
tracker = SimpleTracker(
    max_disappeared=config["tracker_settings"]["max_disappeared"],
    max_distance=config["tracker_settings"]["max_distance"],
)

# Load other settings
detection_threshold = config["detection_threshold"]
track_history = defaultdict(list)