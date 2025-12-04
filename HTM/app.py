from flask import Flask,render_template,jsonify,request
import csv
import os

app=Flask(__name__)



def get_route_data():
    file_path = os.path.join(os.path.dirname(__file__), '..', 'optimal_flight_path.csv')
    with open(file_path, 'r') as file:
        reader = csv.DictReader(file)
        route_data = [row for row in reader]
    return route_data


@app.route('/home')
def home():
    return render_template('h.html')

@app.route('/get-flight-path')
def get():
    try:
        route_data = get_route_data()

        if not route_data:
            return jsonify({"error": "No route data found"}), 404

        return jsonify({"route_data": route_data})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


    
@app.route('/')
def index():
    return render_template('index.html')


if __name__ == '__main__':
    app.run(debug=True)
