from flask import Flask, jsonify, render_template
from flask_cors import CORS
import paho.mqtt.client as mqtt
import ssl
import json
import sqlite3
from datetime import datetime
import threading

app = Flask(__name__)
CORS(app)  # Enable CORS untuk frontend

# Konfigurasi Database
DATABASE = 'sensor_data.db'

def init_db():
    """Inisialisasi database dan tabel"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS data_sensor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            suhu REAL NOT NULL,
            humidity REAL NOT NULL,
            lux INTEGER NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()
    print("Database initialized!")

def insert_sensor_data(suhu, humidity, lux):
    """Insert data sensor ke database"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO data_sensor (suhu, humidity, lux, timestamp)
            VALUES (?, ?, ?, ?)
        ''', (suhu, humidity, lux, datetime.now()))
        conn.commit()
        conn.close()
        print(f"Data inserted: Suhu={suhu}, Humidity={humidity}, LDR={lux}")
        return True
    except Exception as e:
        print(f"Error inserting data: {e}")
        return False

# Callback MQTT
def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("Connected to MQTT Broker!")
        client.subscribe("esp32/dataSensor")
    else:
        print(f"Failed to connect, return code {rc}")

def on_message(client, userdata, msg):
    """Callback saat pesan MQTT diterima"""
    try:
        payload = msg.payload.decode()
        print(f"Received from {msg.topic}: {payload}")
        
        # Replace 'nan' with 'null' agar bisa di-parse JSON
        payload = payload.replace('nan', 'null')
        
        # Parse JSON data
        data = json.loads(payload)
        suhu = data.get('temperature') or 0
        humidity = data.get('humidity') or 0
        ldr = data.get('ldr') or 0
        
        # Validasi data - hanya simpan jika valid
        if suhu != 0 and humidity != 0:
            insert_sensor_data(suhu, humidity, ldr)
            print(f"✓ Data saved: Temp={suhu}°C, Humidity={humidity}%, LDR={ldr}")
        else:
            print(f"⚠ Invalid sensor data (NaN detected), skipping...")
        
    except Exception as e:
        print(f"Error processing message: {e}")

# Setup MQTT Client
mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
mqtt_client.username_pw_set(username="FauzilAdhim", password="Adhim123")
mqtt_client.tls_set(tls_version=ssl.PROTOCOL_TLSv1_2)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message

def start_mqtt():
    """Start MQTT client di thread terpisah"""
    try:
        mqtt_client.connect("24155cb1c346427281a476f22328b935.s1.eu.hivemq.cloud", 8883, 60)
        mqtt_client.loop_forever()
    except Exception as e:
        print(f"MQTT Error: {e}")

# API Routes
@app.route("/")
def index():
    return """Silakan akses dashboard di: <a href="/dashboard">/dashboard</a><br>
    API Endpoints:<br>
    - <a href="/api/data">/api/data</a><br>
    - <a href="/api/data/latest">/api/data/latest</a><br>
    - <a href="/api/data/stats">/api/data/stats</a>"""

@app.route("/api/data", methods=['GET'])
def get_all_data():
    """Ambil semua data sensor dari database"""
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row  # Untuk hasil dalam format dict
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, suhu, humidity, lux, timestamp 
            FROM data_sensor 
            ORDER BY timestamp DESC 
            LIMIT 100
        ''')
        rows = cursor.fetchall()
        conn.close()
        
        # Convert ke list of dict
        data = [dict(row) for row in rows]
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/data/latest", methods=['GET'])
def get_latest_data():
    """Ambil data sensor terbaru"""
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, suhu, humidity, lux, timestamp 
            FROM data_sensor 
            ORDER BY timestamp DESC 
            LIMIT 1
        ''')
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return jsonify(dict(row))
        else:
            return jsonify({"message": "No data available"}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/data/stats", methods=['GET'])
def get_stats():
    """Ambil statistik data sensor"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Rata-rata
        cursor.execute('SELECT AVG(suhu), AVG(humidity), AVG(lux) FROM data_sensor')
        avg = cursor.fetchone()
        
        # Min & Max
        cursor.execute('SELECT MIN(suhu), MAX(suhu), MIN(humidity), MAX(humidity), MIN(lux), MAX(lux) FROM data_sensor')
        minmax = cursor.fetchone()
        
        conn.close()
        
        stats = {
            "average": {
                "suhu": round(avg[0], 2) if avg[0] else 0,
                "humidity": round(avg[1], 2) if avg[1] else 0,
                "lux": round(avg[2], 2) if avg[2] else 0
            },
            "min": {
                "suhu": minmax[0] if minmax[0] else 0,
                "humidity": minmax[2] if minmax[2] else 0,
                "lux": minmax[4] if minmax[4] else 0
            },
            "max": {
                "suhu": minmax[1] if minmax[1] else 0,
                "humidity": minmax[3] if minmax[3] else 0,
                "lux": minmax[5] if minmax[5] else 0
            }
        }
        
        return jsonify(stats)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    # Initialize database
    init_db()
    
    # Start MQTT client di thread terpisah
    mqtt_thread = threading.Thread(target=start_mqtt, daemon=True)
    mqtt_thread.start()
    
    # Run Flask app
    print("Starting Flask server...")
    app.run(host='0.0.0.0', port=5000, debug=True, use_reloader=False)