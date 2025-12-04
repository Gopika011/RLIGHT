# ✈️ Flight Path Optimization using A* Algorithm

This project computes the optimal flight path between two points using the A* search algorithm. The backend (`astar.py`) generates a CSV file containing the optimized route, and the frontend (`HTM/app.py`) visualizes the path on a web interface.

## 📂 Project Structure
```
MAIN_PROJECT/
│
├── flight_data/               # Input data used by A* (coordinates, graph nodes, etc.)
│
├── HTM/                       # Frontend for visualization
│   └── app.py                 # Runs the website to display the flight path
│
├── astar.py                   # A* algorithm implementation (backend)
│
└── optimal_flight_path.csv    # Output file generated after running astar.py
```

## 🚀 How to Run the Project

### 1. Run the A* Backend
Generates the optimal path CSV.
```bash
python astar.py
```

This creates:
```
optimal_flight_path.csv
```

### 2. Run the Visualization Website
Navigate to the frontend folder:
```bash
cd HTM
python app.py
```

Then open your browser and go to:
```
http://127.0.0.1:5000
```

Here you will see the optimized flight path displayed using the data from the CSV.

## 📋 Prerequisites

- Python 3.x
- Required Python packages (install using pip):
```bash
  pip install flask pandas numpy
```

## 🔧 Configuration

- Input flight data should be placed in the `flight_data/` directory
- Modify algorithm parameters in `astar.py` as needed
- Customize visualization settings in `HTM/app.py`

## 📊 Output

The `optimal_flight_path.csv` file contains:
- Waypoint coordinates
- Distance calculations
- Route optimization data


**Note:** Make sure all dependencies are installed before running the project.