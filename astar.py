"""
A* Flight Path Optimizer - Constraint-Based with Historical Data Integration
Finds fuel-optimal path respecting historical corridor + uses current weather
"""

import heapq
import numpy as np
import csv
import requests
import glob
import os
import pandas as pd
from math import radians, sin, cos, sqrt, atan2, degrees
from scipy.interpolate import griddata
from datetime import datetime


class HistoricalDataProcessor:
    """Extract corridor constraints and weather patterns from historical CSVs"""
    
    def __init__(self, csv_dir='./flight_data/'):
        """
        Args:
            csv_dir: Directory containing historical flight CSVs
        """
        self.csv_dir = csv_dir
        self.all_points = []  # All waypoints from all flights
        self.all_weather = []  # All weather observations
        self.corridor_bounds = None
        
        print("Loading historical flight data...")
        self._load_historical_data()
        self._compute_corridor_bounds()
    
    def _load_historical_data(self):
        """Load and parse all CSV files"""
        csv_files = sorted(glob.glob(os.path.join(self.csv_dir, '*.csv')))
        
        if not csv_files:
            raise ValueError(f"No CSV files found in {self.csv_dir}")
        
        print(f"Found {len(csv_files)} flight files\n")
        
        for csv_file in csv_files:
            try:
                df = pd.read_csv(csv_file)
                
                # Parse Position column
                if 'Position' in df.columns:
                    positions = df['Position'].astype(str).str.split(',', expand=True)
                    df['latitude'] = pd.to_numeric(positions[0], errors='coerce')
                    df['longitude'] = pd.to_numeric(positions[1], errors='coerce')
                
                # Standardize altitude column
                if 'Altitude' in df.columns:
                    df['altitude'] = df['Altitude']
                
                # Keep relevant columns
                keep_cols = ['latitude', 'longitude', 'altitude', 'temperature', 
                            'wind_speed', 'wind_direction']
                df = df[[c for c in keep_cols if c in df.columns]].dropna()
                
                # Store all points
                for _, row in df.iterrows():
                    self.all_points.append({
                        'lat': row['latitude'],
                        'lon': row['longitude'],
                        'alt': row['altitude'],
                        'temp': row.get('temperature', 25),
                        'wind_speed': row.get('wind_speed', 0),
                        'wind_dir': row.get('wind_direction', 0)
                    })
                    
                    self.all_weather.append({
                        'lat': row['latitude'],
                        'lon': row['longitude'],
                        'alt': row['altitude'],
                        'temp': row.get('temperature', 25),
                        'wind_speed': row.get('wind_speed', 0),
                        'wind_dir': row.get('wind_direction', 0)
                    })
            
            except Exception as e:
                print(f"Error loading {csv_file}: {e}")
                continue
        
        print(f"Loaded {len(self.all_points)} waypoints from historical data")
        print(f"Loaded {len(self.all_weather)} weather observations\n")
    
    def _compute_corridor_bounds(self):
        """Define valid flight corridor from historical paths"""
        if not self.all_points:
            raise ValueError("No historical data loaded")
        
        lats = [p['lat'] for p in self.all_points]
        lons = [p['lon'] for p in self.all_points]
        alts = [p['alt'] for p in self.all_points]
        
        self.corridor_bounds = {
            'lat_min': min(lats) - 0.5,
            'lat_max': max(lats) + 0.5,
            'lon_min': min(lons) - 0.5,
            'lon_max': max(lons) + 0.5,
            'alt_min': max(min(alts), 500),
            'alt_max': min(max(alts), 35000)
        }
        
        print("Historical Corridor Bounds:")
        print(f"  Latitude: {self.corridor_bounds['lat_min']:.2f} to {self.corridor_bounds['lat_max']:.2f}")
        print(f"  Longitude: {self.corridor_bounds['lon_min']:.2f} to {self.corridor_bounds['lon_max']:.2f}")
        print(f"  Altitude: {self.corridor_bounds['alt_min']:.0f} to {self.corridor_bounds['alt_max']:.0f}m\n")
    
    def get_historical_weather(self, lat, lon, alt):
        """Get averaged historical weather at location"""
        # Find nearest historical observations
        distances = []
        for w in self.all_weather:
            dist = sqrt((w['lat']-lat)**2 + (w['lon']-lon)**2 + (w['alt']-alt/1000)**2)
            distances.append((dist, w))
        
        # Average 5 nearest observations
        nearest = sorted(distances, key=lambda x: x[0])[:5]
        
        if not nearest:
            return {'wind_u': 0, 'wind_v': 0, 'temp': 25, 'pressure': 1013.25}
        
        avg_wind_speed = np.mean([w[1]['wind_speed'] for w in nearest])
        avg_wind_dir = np.mean([w[1]['wind_dir'] for w in nearest])
        avg_temp = np.mean([w[1]['temp'] for w in nearest])
        
        # Convert to components
        wind_dir_rad = radians(avg_wind_dir)
        wind_u = avg_wind_speed * sin(wind_dir_rad)
        wind_v = avg_wind_speed * cos(wind_dir_rad)
        
        return {
            'wind_u': wind_u,
            'wind_v': wind_v,
            'temp': avg_temp,
            'pressure': 1013.25
        }


class WeatherAPI:
    """Fetch and blend current weather with historical patterns"""
    
    def __init__(self, api_key, historical_processor):
        """
        Args:
            api_key: WeatherAPI key (can be None for testing)
            historical_processor: HistoricalDataProcessor instance
        """
        self.api_key = api_key
        self.historical = historical_processor
        self.base_url = "https://api.weatherapi.com/v1/current.json"
        self.use_live_weather = api_key is not None and api_key != "SKIP_API"
        
        if self.use_live_weather:
            print("Live weather enabled (WeatherAPI)")
        else:
            print("Using historical weather patterns only (no live API)\n")
    
    def get_weather_at_point(self, lat, lon, alt):
        """Get weather at point - blend live + historical"""
        
        if self.use_live_weather:
            return self._get_live_weather(lat, lon, alt)
        else:
            return self.historical.get_historical_weather(lat, lon, alt)
    
    def _get_live_weather(self, lat, lon, alt):
        """Fetch from WeatherAPI and blend with historical"""
        try:
            params = {
                'key': self.api_key,
                'q': f"{lat},{lon}",
                'aqi': 'yes'
            }
            
            response = requests.get(self.base_url, params=params, timeout=5)
            data = response.json()
            
            if 'error' in data:
                print(f"WeatherAPI error, using historical: {data['error']['message']}")
                return self.historical.get_historical_weather(lat, lon, alt)
            
            current = data['current']
            # Convert wind from kph to m/s
            wind_speed_kph = current.get('wind_kph', current.get('wind_mps', 0))
            wind_speed = wind_speed_kph / 3.6 if wind_speed_kph < 100 else wind_speed_kph  # Convert kph to m/s
            wind_dir = current.get('wind_degree', 0)
            wind_dir_rad = radians(wind_dir)
            
            wind_u = wind_speed * sin(wind_dir_rad)
            wind_v = wind_speed * cos(wind_dir_rad)
            
            return {
                'wind_u': wind_u,
                'wind_v': wind_v,
                'temp': current['temp_c'],
                'pressure': current['pressure_mb']
            }
        
        except Exception as e:
            print(f"Weather fetch error: {e}, using historical")
            return self.historical.get_historical_weather(lat, lon, alt)


class FuelModel:
    """Calculate fuel consumption"""
    
    def __init__(self):
        self.cruise_speed = 230  # m/s
        self.max_fuel_flow = 5.0  # kg/s
    
    def get_fuel_burn_rate(self, altitude_m, speed_ms, temperature_c, weight_kg=60000):
        """Fuel burn rate in kg/s"""
        
        pressure_ratio = (1 - 0.0065 * altitude_m / 288.15) ** 5.255
        altitude_efficiency = 1.0 / (pressure_ratio + 0.01)
        
        speed_ratio = speed_ms / self.cruise_speed
        speed_factor = 0.5 + 0.5 * (speed_ratio ** 2)
        
        temp_correction = 1.0 + (temperature_c - 15) * 0.003
        weight_factor = weight_kg / 60000.0
        
        fuel_flow = self.max_fuel_flow * speed_factor * altitude_efficiency * temp_correction * weight_factor
        
        return max(fuel_flow, 0.5)
    
    def calculate_edge_cost(self, lat1, lon1, alt1, lat2, lon2, alt2, 
                           weather_api, speed_ms=230):
        """Calculate fuel cost between waypoints"""
        
        # Distance
        dlat = radians(lat2 - lat1)
        dlon = radians(lon2 - lon1)
        a = sin(dlat/2)**2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon/2)**2
        c = 2 * atan2(sqrt(a), sqrt(1-a))
        horizontal_dist = 6371000 * c
        
        vertical_dist = abs(alt2 - alt1)
        total_dist = sqrt(horizontal_dist**2 + vertical_dist**2)
        
        if total_dist < 1:
            return 0.01, 0.01
        
        # Weather at midpoint
        mid_lat = (lat1 + lat2) / 2
        mid_lon = (lon1 + lon2) / 2
        weather = weather_api.get_weather_at_point(mid_lat, mid_lon, (alt1 + alt2) / 2)
        
        # Wind calculation
        heading = atan2(dlon, dlat)
        wind_u = weather['wind_u']
        wind_v = weather['wind_v']
        heading_u = sin(heading)
        heading_v = cos(heading)
        
        headwind = wind_u * heading_u + wind_v * heading_v
        effective_speed = max(speed_ms - headwind, 50)
        
        # Fuel and time
        time_sec = total_dist / effective_speed
        avg_alt = (alt1 + alt2) / 2
        
        fuel_burn_rate = self.get_fuel_burn_rate(avg_alt, effective_speed, weather['temp'])
        fuel_kg = fuel_burn_rate * time_sec
        
        return fuel_kg, time_sec


class FlightPathOptimizer:
    """A* pathfinding constrained by historical corridor"""
    
    def __init__(self, weather_api, fuel_model, historical_processor, grid_spacing=0.3):
        """
        Args:
            weather_api: WeatherAPI instance
            fuel_model: FuelModel instance
            historical_processor: HistoricalDataProcessor instance
            grid_spacing: Grid spacing in degrees
        """
        self.weather_api = weather_api
        self.fuel_model = fuel_model
        self.historical = historical_processor
        self.grid_spacing = grid_spacing
        
        self.altitudes = [1000, 3000, 5000, 8000, 10000, 12000, 15000, 18000, 20000, 25000, 30000, 33000]
        
        self.start = (10.1538, 76.3890)
        self.goal = (28.7041, 77.1025)
        self.start_alt = 1000
        self.goal_alt = 500
        
        bounds = self.historical.corridor_bounds
        self.lat_min = bounds['lat_min']
        self.lat_max = bounds['lat_max']
        self.lon_min = bounds['lon_min']
        self.lon_max = bounds['lon_max']
    
    def heuristic(self, lat, lon, alt):
        """Fuel estimate to goal"""
        dlat = self.goal[0] - lat
        dlon = self.goal[1] - lon
        dalt = self.goal_alt - alt
        
        a = sin(radians(dlat/2))**2 + cos(radians(lat)) * cos(radians(self.goal[0])) * sin(radians(dlon/2))**2
        c = 2 * atan2(sqrt(a), sqrt(1-a))
        horizontal_dist = 6371000 * c
        total_dist = sqrt(horizontal_dist**2 + dalt**2)
        
        time_estimate = total_dist / 230
        fuel_estimate = time_estimate * 2.5
        
        return fuel_estimate
    
    def get_neighbors(self, lat, lon, alt):
        """Adjacent waypoints within corridor"""
        neighbors = []
        
        # Horizontal neighbors
        for dlat in [-self.grid_spacing, 0, self.grid_spacing]:
            for dlon in [-self.grid_spacing, 0, self.grid_spacing]:
                if dlat == 0 and dlon == 0:
                    continue
                
                new_lat = lat + dlat
                new_lon = lon + dlon
                
                # Corridor constraint
                if not (self.lat_min <= new_lat <= self.lat_max and 
                       self.lon_min <= new_lon <= self.lon_max):
                    continue
                
                neighbors.append((new_lat, new_lon, alt))
        
        # Altitude changes
        for new_alt in self.altitudes:
            if new_alt != alt:
                neighbors.append((lat, lon, new_alt))
        
        return neighbors
    
    def find_optimal_path(self):
        """A* search"""
        print("Starting A* pathfinding...")
        print(f"Start: {self.start} @ {self.start_alt}m")
        print(f"Goal: {self.goal} @ {self.goal_alt}m")
        print(f"Grid spacing: {self.grid_spacing}°\n")
        
        counter = 0
        start_node = (self.start[0], self.start[1], self.start_alt)
        goal_node = (self.goal[0], self.goal[1], self.goal_alt)
        
        open_set = [(0, counter, start_node)]
        counter += 1
        
        came_from = {}
        g_score = {start_node: 0}
        f_score = {start_node: self.heuristic(*start_node)}
        closed_set = set()
        
        iteration = 0
        while open_set:
            iteration += 1
            if iteration % 50 == 0:
                print(f"Iteration {iteration}: {len(open_set)} nodes in queue")
            
            _, _, current = heapq.heappop(open_set)
            
            if current in closed_set:
                continue
            closed_set.add(current)
            
            if (abs(current[0] - goal_node[0]) < self.grid_spacing and
                abs(current[1] - goal_node[1]) < self.grid_spacing and
                abs(current[2] - goal_node[2]) < 1000):
                
                print(f"Goal reached in {iteration} iterations!\n")
                return self._reconstruct_path(came_from, current, start_node)
            
            for neighbor in self.get_neighbors(*current):
                if neighbor in closed_set:
                    continue
                
                fuel_cost, _ = self.fuel_model.calculate_edge_cost(
                    current[0], current[1], current[2],
                    neighbor[0], neighbor[1], neighbor[2],
                    self.weather_api
                )
                
                tentative_g = g_score[current] + fuel_cost
                
                if neighbor not in g_score or tentative_g < g_score[neighbor]:
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    f_score[neighbor] = tentative_g + self.heuristic(*neighbor)
                    heapq.heappush(open_set, (f_score[neighbor], counter, neighbor))
                    counter += 1
        
        print("No path found!")
        return None
    
    def _reconstruct_path(self, came_from, current, start):
        """Reconstruct path"""
        path = [current]
        while current in came_from:
            current = came_from[current]
            path.append(current)
        path.reverse()
        return path


def interpolate_path_to_100_waypoints(path):
    """Interpolate path to at least 100 waypoints"""
    if len(path) >= 100:
        # Already enough, sample evenly
        indices = np.linspace(0, len(path) - 1, 100, dtype=int)
        return [path[i] for i in indices]
    
    # Interpolate between waypoints
    expanded_path = [path[0]]
    
    for i in range(len(path) - 1):
        lat1, lon1, alt1 = path[i]
        lat2, lon2, alt2 = path[i + 1]
        
        # Number of interpolated points between these two
        points_between = max(2, int(100 / len(path)))
        
        for t in np.linspace(0.1, 0.9, points_between):
            lat = lat1 + t * (lat2 - lat1)
            lon = lon1 + t * (lon2 - lon1)
            alt = alt1 + t * (alt2 - alt1)
            expanded_path.append((lat, lon, alt))
        
        expanded_path.append(path[i + 1])
    
    # Sample to exactly 100 waypoints
    if len(expanded_path) > 100:
        indices = np.linspace(0, len(expanded_path) - 1, 100, dtype=int)
        return [expanded_path[i] for i in indices]
    
    return expanded_path


def export_path_to_csv(waypoints, output_file='optimal_flight_path.csv'):
    """Export with at least 100 waypoints"""
    
    waypoints = interpolate_path_to_100_waypoints(waypoints)
    
    with open(output_file, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Sequence', 'Latitude', 'Longitude', 'Altitude', 'Timestamp'])
        
        for i, (lat, lon, alt) in enumerate(waypoints):
            timestamp = i  # Can be replaced with actual flight time calculation
            writer.writerow([i, f"{lat:.6f}", f"{lon:.6f}", f"{alt:.1f}", timestamp])
    
    print(f"Optimal path exported to: {output_file}")
    print(f"Total waypoints: {len(waypoints)}")
    print(f"Start: ({waypoints[0][0]:.4f}, {waypoints[0][1]:.4f}, {waypoints[0][2]:.0f}m)")
    print(f"End: ({waypoints[-1][0]:.4f}, {waypoints[-1][1]:.4f}, {waypoints[-1][2]:.0f}m)")


if __name__ == "__main__":
    # Get WeatherAPI key from https://www.weatherapi.com/
    # Use "SKIP_API" to test with historical data only
    API_KEY = "SKIP_API"  # Change to your actual key to use live weather
    
    print("="*70)
    print("A* Flight Path Optimizer - Historical Data + Current Weather")
    print("="*70 + "\n")
    
    # Load historical data
    try:
        historical = HistoricalDataProcessor(csv_dir='./flight_data/')
    except ValueError as e:
        print(f"Error: {e}")
        print("Make sure your CSV files are in ./flight_data/ directory")
        exit(1)
    
    # Initialize weather and optimizer
    weather_api = WeatherAPI(API_KEY, historical)
    fuel_model = FuelModel()
    
    optimizer = FlightPathOptimizer(
        weather_api,
        fuel_model,
        historical,
        grid_spacing=0.3  # 0.3° spacing for finer path
    )
    
    # Find optimal path
    optimal_path = optimizer.find_optimal_path()
    
    if optimal_path:
        export_path_to_csv(optimal_path, 'optimal_flight_path.csv')
        print("\n" + "="*70)
        print("Path ready for CesiumJS!")
        print("="*70)
    else:
        print("Failed to find optimal path")