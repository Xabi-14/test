from flask import Flask, render_template_string, jsonify
from influxdb_client import InfluxDBClient
import random, time, os

app = Flask(__name__)

# -----------------------------
# InfluxDB configuration
# -----------------------------
INFLUXDB_URL = os.getenv("INFLUXDB_URL", "http://localhost:8086")
INFLUXDB_TOKEN = os.getenv("INFLUXDB_TOKEN", "my-super-secret-auth-token")
INFLUXDB_ORG = os.getenv("INFLUXDB_ORG", "myorg")
INFLUXDB_BUCKET = os.getenv("INFLUXDB_BUCKET", "sensor_data")

# Initialize InfluxDB client
influx_client = InfluxDBClient(url=INFLUXDB_URL, token=INFLUXDB_TOKEN, org=INFLUXDB_ORG)
query_api = influx_client.query_api()

# -----------------------------
# Data generator functions
# -----------------------------
def get_latest_data():
    """Fetch latest sensor data from InfluxDB"""
    query = f'''
    from(bucket: "{INFLUXDB_BUCKET}")
      |> range(start: -5m)
      |> filter(fn: (r) => r["_measurement"] == "mqtt_consumer")
      |> filter(fn: (r) => r["_field"] == "temperature" or r["_field"] == "power")
      |> last()
    '''
    
    try:
        result = query_api.query(query=query)
        
        data = {"temperature": 0, "power": 0, "downtime": 0}
        
        for table in result:
            for record in table.records:
                field = record.get_field()
                value = record.get_value()
                
                if field == "temperature":
                    data["temperature"] = round(value, 1)
                elif field == "power":
                    data["power"] = int(value)
        
        # Check if data is recent (within last 2 minutes)
        if data["temperature"] == 0 and data["power"] == 0:
            data["downtime"] = 1
        
        return data
    
    except Exception as e:
        print(f"Error fetching data: {e}")
        # Return fallback data if InfluxDB is unavailable
        return {"temperature": 25, "power": 500, "downtime": 1}

def calculate_health(data):
    score = 100
    if data["temperature"] > 75: score -= 30
    elif data["temperature"] > 70: score -= 15
    if data["power"] > 1400: score -= 25
    elif data["power"] > 1200: score -= 10
    if data["downtime"] == 1: score -= 35
    return max(score, 0)

def generate_history(points=60):
    """Fetch historical data from InfluxDB"""
    query = f'''
    from(bucket: "{INFLUXDB_BUCKET}")
      |> range(start: -1h)
      |> filter(fn: (r) => r["_measurement"] == "mqtt_consumer")
      |> filter(fn: (r) => r["_field"] == "temperature" or r["_field"] == "power")
      |> aggregateWindow(every: 1m, fn: mean, createEmpty: false)
      |> yield(name: "mean")
    '''
    
    try:
        result = query_api.query(query=query)
        
        timestamps = []
        temperatures = []
        powers = []
        
        temp_data = {}
        power_data = {}
        
        for table in result:
            for record in table.records:
                field = record.get_field()
                value = record.get_value()
                time = record.get_time()
                timestamp = int(time.timestamp() * 1000)
                
                if field == "temperature":
                    temp_data[timestamp] = round(value, 1)
                elif field == "power":
                    power_data[timestamp] = int(value)
        
        # Merge data by timestamps
        all_timestamps = sorted(set(list(temp_data.keys()) + list(power_data.keys())))
        
        for ts in all_timestamps[-points:]:
            timestamps.append(ts)
            temperatures.append(temp_data.get(ts, temperatures[-1] if temperatures else 25))
            powers.append(power_data.get(ts, powers[-1] if powers else 500))
        
        return {
            "timestamps": timestamps,
            "temperature": temperatures,
            "power": powers,
        }
    
    except Exception as e:
        print(f"Error fetching history: {e}")
        # Return fallback data
        import time
        now = int(time.time())
        return {
            "timestamps": [(now - (points - i) * 60) * 1000 for i in range(points)],
            "temperature": [25] * points,
            "power": [500] * points,
        }

# -----------------------------
# Homepage
# -----------------------------
@app.route("/")
def homepage():
    data = get_latest_data()
    health = calculate_health(data)
    return render_template_string("""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Digital Twin Portal</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
  <style>
    :root {
      --bg-gradient: linear-gradient(135deg, #0f172a 0%, #0b1220 100%);
      --bg-card: rgba(30, 41, 59, 0.5);
      --primary: #667eea;
      --accent: #ff6b6b;
      --success: #38ef7d;
      --muted: rgba(255,255,255,0.85);
      --card-bg: rgba(30, 41, 59, 0.4);
      --glass-border: rgba(255,255,255,0.09);
      --glass-glow: rgba(31, 38, 135, 0.37);
      --text-color: #e6eef8;
      --shadow: 0 10px 40px rgba(2,6,23,0.6);
      --accent-ghost: rgba(255,107,107,0.08);
      --primary-ghost: rgba(102,126,234,0.08);
    }

    body.theme-light {
      --bg-gradient: linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%);
      --bg-card: rgba(255,255,255,0.9);
      --primary: #4f46e5;
      --accent: #e11d48;
      --success: #059669;
      --muted: rgba(17,24,39,0.75);
      --card-bg: rgba(255,255,255,0.95);
      --glass-border: rgba(15,23,42,0.06);
      --glass-glow: rgba(99,102,241,0.08);
      --text-color: #0b1220;
      --shadow: 0 8px 30px rgba(2,6,23,0.06);
      --accent-ghost: rgba(225,29,72,0.06);
      --primary-ghost: rgba(79,70,229,0.06);
    }

    body {
      background: var(--bg-gradient);
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--text-color);
      margin: 0;
      padding: 0;
      transition: background 0.35s ease, color 0.35s ease;
    }

    /* Maximize space usage with minimal padding */
    .container-fluid { 
      padding: 1rem;
      max-width: 100%;
      width: 100%;
      box-sizing: border-box;
    }

    .dashboard-grid {
      display: grid;
      grid-template-columns: repeat(12, 1fr);
      grid-gap: 1rem;
    }

    /* Card layouts */
    .card-header { display: flex; align-items: center; gap: 10px; }
    .card-header-between { display: flex; align-items: center; justify-content: space-between; }
    .card-title { margin: 0; font-weight: 600; font-size: 1.1rem; }
    .card-subtitle { margin: 0; color: var(--muted); font-size: 0.85rem; }

    .dashboard-card {
      background: var(--card-bg);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      border: 1px solid var(--glass-border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 1rem;
      transition: transform 0.28s ease, box-shadow 0.28s ease;
    }
    .dashboard-card:hover { transform: translateY(-3px); box-shadow: 0 15px 50px rgba(2,6,23,0.15); }
    
    /* Health score section */
    .health-card { grid-column: span 3; }
    .health-visual { text-align: center; }
    .health-label { font-size: 0.85rem; color: var(--muted); }
    .health-value { font-size: 1.25rem; font-weight: bold; margin-top: 4px; }
    .health-metrics { 
      display: grid; 
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
      margin-top: 1rem;
    }
    .health-metric { text-align: center; }

    /* Charts section */
    .charts-card { grid-column: span 9; }
    .chart-container {
      background: var(--bg-card);
      border-radius: 8px; 
      padding: 12px;
      margin-top: 10px;
      height: 280px;
    }

    /* Analytics cards */
    .alerts-card { grid-column: span 5; }
    .analytics-card { grid-column: span 7; }
    
    /* Analytics grid */
    .analytics-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
      gap: 15px;
      margin-top: 15px;
    }
    .analytics-item {
      background: var(--bg-card);
      border-radius: 8px;
      padding: 15px;
      text-align: center;
    }
    .analytics-value { 
      font-size: 1.75rem; 
      font-weight: 700; 
      margin: 8px 0 5px;
    }
    .analytics-label {
      font-size: 0.8rem;
      color: var(--muted);
    }

    /* Alert styling */
    .alert-item { 
      display: flex;
      align-items: center;
      gap: 12px;
      padding: 12px 15px;
      border-radius: 8px;
      background: var(--bg-card);
      margin-bottom: 10px;
      transition: transform .2s ease;
    }
    .alert-item:hover { transform: translateX(5px); }
    .alert-icon { 
      font-size: 1.2rem;
      width: 18px;
      text-align: center;
    }
    .alert-content {
      flex: 1;
    }
    .alert-title {
      font-weight: 500;
      margin-bottom: 3px;
    }
    .alert-time {
      font-size: 0.8rem;
      color: var(--muted);
    }

    /* Badge & Icons */
    .status-badge {
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 0.7rem;
      font-weight: 600;
      text-transform: uppercase;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      white-space: nowrap;
    }
    .status-running { background: linear-gradient(135deg, var(--success), #2bd582); color: #072b14; }
    .status-downtime { background: linear-gradient(135deg, var(--accent), #dd445b); color: #fff; }
    
    .icon-box {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: white;
    }
    .icon-health { background: linear-gradient(135deg, var(--success), #1dd6a1); }
    .icon-chart { background: linear-gradient(135deg, var(--primary), #7c5cff); }
    .icon-alert { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }
    .icon-analytics { background: linear-gradient(135deg, #fad961 0%, #f76b1c 100%); }
    
    .text-success { color: var(--success) !important; }
    .text-danger { color: var(--accent) !important; }
    .text-muted { color: var(--muted) !important; }

    /* Header & navigation */
    .dashboard-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 1.25rem;
    }
    .app-brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand-logo {
      width: 40px;
      height: 40px;
      border-radius: 10px;
      background: rgba(102,126,234,0.2);
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--primary);
      font-size: 1.2rem;
    }
    .brand-text h1 {
      font-size: 1.5rem;
      margin: 0;
      background: linear-gradient(135deg, var(--primary), #7c5cff);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      font-weight: 700;
    }
    .brand-text p {
      margin: 0;
      font-size: 0.8rem;
      color: var(--muted);
    }
    
    .nav-actions {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .nav-btn {
      background: transparent;
      border: 1px solid var(--glass-border);
      color: var(--text-color);
      padding: 8px 12px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      text-decoration: none;
      transition: all 0.2s ease;
    }
    .nav-btn:hover { 
      transform: translateY(-3px); 
      box-shadow: 0 8px 30px rgba(2,6,23,0.08); 
      text-decoration: none; 
    }
    .nav-btn.active {
      background: var(--primary);
      color: white;
    }
    .nav-btn-icon {
      font-size: 0.9rem;
    }
    .nav-btn-text {
      font-size: 0.85rem;
      font-weight: 500;
    }

    /* Live badge */
    .badge-live {
      padding: 5px 10px;
      border-radius: 999px;
      background: linear-gradient(90deg,var(--success),#22c55e);
      color: #072b14;
      font-size: 0.75rem;
      font-weight: 600;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }
    .badge-live i {
      font-size: 0.6rem;
    }

    /* Theme toggle */
    .theme-toggle {
      background: rgba(255,255,255,0.06);
      border: 1px solid var(--glass-border);
      color: var(--text-color);
      padding: 8px 12px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      transition: all 0.25s ease;
    }
    .theme-toggle:hover { 
      transform: translateY(-3px); 
      box-shadow: 0 8px 30px rgba(2,6,23,0.08);
    }

    /* Footer */
    .dashboard-footer {
      text-align: center;
      padding: 15px 0 5px;
    }
    .footer-text {
      color: var(--muted);
      font-size: 0.8rem;
    }

    /* Responsive adjustments */
    @media (max-width: 1200px) {
      .health-card { grid-column: span 4; }
      .charts-card { grid-column: span 8; }
      .alerts-card { grid-column: span 5; }
      .analytics-card { grid-column: span 7; }
    }

    @media (max-width: 992px) {
      .health-card { grid-column: span 5; }
      .charts-card { grid-column: span 7; }
      .alerts-card { grid-column: span 12; }
      .analytics-card { grid-column: span 12; }
      .brand-text p { display: none; }
    }

    @media (max-width: 768px) {
      .dashboard-grid {
        display: flex;
        flex-direction: column;
      }
      .health-metrics {
        grid-template-columns: repeat(3, 1fr);
      }
      .dashboard-header {
        flex-direction: column;
        align-items: flex-start;
        gap: 15px;
      }
      .nav-actions {
        width: 100%;
        justify-content: flex-end;
      }
      .nav-btn-text {
        display: none;
      }
      .analytics-grid {
        grid-template-columns: repeat(2, 1fr);
      }
    }

    @media (max-width: 480px) {
      .health-metrics {
        grid-template-columns: repeat(1, 1fr);
      }
    }
  </style>
</head>
<body>
<div class="container-fluid">
  <!-- Header -->
  <div class="dashboard-header">
    <div class="app-brand">
      <div class="brand-logo">
        <i class="fas fa-microchip"></i>
      </div>
      <div class="brand-text">
        <h1>Digital Twin Portal</h1>
        <p>Low Cost Digital Twin Development for SMEs</p>
      </div>
    </div>

    <div class="nav-actions">
      <div id="themeToggle" class="theme-toggle" title="Toggle theme">
        <i id="themeIcon" class="fas fa-moon"></i>
        <span id="themeLabel" class="nav-btn-text">Dark</span>
      </div>
      <a href="/alerts" class="nav-btn" title="Alerts">
        <i class="fas fa-exclamation-triangle nav-btn-icon"></i>
        <span class="nav-btn-text">Alerts</span>
      </a>
      <a href="/reports" class="nav-btn" title="Reports">
        <i class="fas fa-chart-bar nav-btn-icon"></i>
        <span class="nav-btn-text">Reports</span>
      </a>
    </div>
  </div>

  <!-- Dashboard Grid -->
  <div class="dashboard-grid">
    <!-- Health Score Card -->
    <div class="dashboard-card health-card">
      <div class="card-header">
        <div class="icon-box icon-health">
          <i class="fas fa-heartbeat"></i>
        </div>
        <div>
          <h2 class="card-title">Machine Health Score</h2>
        </div>
      </div>
      
      <div class="health-visual mt-3">
        <canvas id="healthChart" width="160" height="160"></canvas>
      </div>
      
      <div class="health-metrics">
        <div class="health-metric">
          <div class="health-label">Temperature</div>
          <div class="health-value"><span id="temp">{{ temp }}</span>°C</div>
        </div>
        <div class="health-metric">
          <div class="health-label">Power</div>
          <div class="health-value"><span id="power">{{ power }}</span>W</div>
        </div>
        <div class="health-metric">
          <div class="health-label">Status</div>
          <div id="status" class="mt-1">
            {% if downtime == 1 %}
              <span class="status-badge status-downtime">
                <i class="fas fa-exclamation-triangle"></i>Down
              </span>
            {% else %}
              <span class="status-badge status-running">
                <i class="fas fa-check"></i>Running
              </span>
            {% endif %}
          </div>
        </div>
      </div>
    </div>
    
    <!-- Charts Card -->
    <div class="dashboard-card charts-card">
      <div class="card-header-between">
        <div class="card-header">
          <div class="icon-box icon-chart">
            <i class="fas fa-chart-line"></i>
          </div>
          <div>
            <h2 class="card-title">Real-Time Performance</h2>
            <p class="card-subtitle">Live temperature and power consumption trends</p>
          </div>
        </div>
        <div class="badge-live">
          <i class="fas fa-circle"></i>Live
        </div>
      </div>
      
      <div class="chart-container">
        <canvas id="mainChart"></canvas>
      </div>
    </div>
    
    <!-- Alerts Card -->
    <div class="dashboard-card alerts-card">
      <div class="card-header">
        <div class="icon-box icon-alert">
          <i class="fas fa-bell"></i>
        </div>
        <div>
          <h2 class="card-title">Active Alerts</h2>
          <p class="card-subtitle">Real-time system notifications</p>
        </div>
      </div>
      
      <div id="alertsList" class="mt-3">
        <!-- Alerts populated by JavaScript -->
      </div>
    </div>
    
    <!-- Analytics Card -->
    <div class="dashboard-card analytics-card">
      <div class="card-header">
        <div class="icon-box icon-analytics">
          <i class="fas fa-chart-pie"></i>
        </div>
        <div>
          <h2 class="card-title">Performance Analytics</h2>
          <p class="card-subtitle">Current session averages</p>
        </div>
      </div>
      
      <div class="analytics-grid">
        <div class="analytics-item">
          <div class="analytics-label">Average Temperature</div>
          <div class="analytics-value" id="avgTemp">-</div>
        </div>
        <div class="analytics-item">
          <div class="analytics-label">Average Power</div>
          <div class="analytics-value" id="avgPower">-</div>
        </div>
        <div class="analytics-item">
          <div class="analytics-label">Efficiency</div>
          <div class="analytics-value">94.2%</div>
        </div>
        <div class="analytics-item">
          <div class="analytics-label">Uptime</div>
          <div class="analytics-value">23.5h</div>
        </div>
      </div>
    </div>
  </div>
  
  <!-- Footer -->
  <div class="dashboard-footer">
    <div class="footer-text">
      <i class="fas fa-cog me-2"></i>
      Prototype — Low Cost Digital Twin Development for Small &amp; Medium Enterprises
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns"></script>
<script>
// Helpers for theme-aware colors
function themeColor(varName, fallback) {
  const v = getComputedStyle(document.body).getPropertyValue(varName);
  return (v && v.trim()) || fallback;
}

// API functions
async function fetchData() { 
  try {
    const response = await fetch('/api/data');
    return await response.json();
  } catch (error) {
    console.error('Error fetching data:', error);
    return null;
  }
}

async function fetchHistory() { 
  try {
    const response = await fetch('/api/history');
    return await response.json();
  } catch (error) {
    console.error('Error fetching history:', error);
    return null;
  }
}

let mainChart, healthChart;
function createMainChart(ctx, labels, tempData, powerData, colors) {
  return new Chart(ctx, {
    type: 'line',
    data: { 
      labels: labels,
      datasets: [
        { 
          label: 'Temperature (°C)', 
          data: tempData, 
          yAxisID: 'y1',
          borderColor: colors.tempBorder,
          backgroundColor: colors.tempBg,
          borderWidth: 2,
          fill: true,
          tension: 0.35,
          pointRadius: 1.5,
          pointHoverRadius: 5
        },
        { 
          label: 'Power (W)', 
          data: powerData, 
          yAxisID: 'y2',
          borderColor: colors.powerBorder,
          backgroundColor: colors.powerBg,
          borderWidth: 2,
          fill: true,
          tension: 0.35,
          pointRadius: 1.5,
          pointHoverRadius: 5
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: { 
          position: 'top', 
          align: 'end',
          labels: { 
            padding: 8, 
            usePointStyle: true,
            boxHeight: 6
          } 
        }
      },
      scales: {
        x: { 
          type: 'time', 
          time: { unit: 'minute', displayFormats: { minute: 'HH:mm' } }, 
          grid: { display: false },
          ticks: { maxRotation: 0 } 
        },
        y1: { 
          type: 'linear', 
          position: 'left', 
          title: { display: false, text: 'Temperature (°C)' }, 
          grid: { color: 'rgba(255,255,255,0.05)' } 
        },
        y2: { 
          type: 'linear', 
          position: 'right', 
          title: { display: false, text: 'Power (W)' }, 
          grid: { drawOnChartArea: false } 
        }
      }
    }
  });
}

function createHealthChart(ctx, health, healthColor) {
  return new Chart(ctx, {
    type: 'doughnut',
    data: {
      datasets: [{
        data: [health, 100-health],
        backgroundColor: [healthColor, 'rgba(255,255,255,0.06)'],
        borderWidth: 0,
        cutout: '75%'
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false }, tooltip: { enabled: false } }
    },
    plugins: [{
      id: 'centerText',
      beforeDraw: function(chart) {
        const ctx = chart.ctx;
        const centerX = (chart.chartArea.left + chart.chartArea.right) / 2;
        const centerY = (chart.chartArea.top + chart.chartArea.bottom) / 2;
        ctx.save();
        ctx.font = "bold 24px sans-serif";
        ctx.fillStyle = getComputedStyle(document.body).getPropertyValue('--text-color') || '#fff';
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(health + "%", centerX, centerY - 6);
        ctx.font = "600 10px sans-serif";
        ctx.fillStyle = "rgba(255,255,255,0.75)";
        ctx.fillText("Health", centerX, centerY + 16);
        ctx.restore();
      }
    }]
  });
}

function applyChartTheme() {
  if (!mainChart && !healthChart) return;
  const colors = {
    tempBorder: themeColor('--accent', '#ff6b6b'),
    powerBorder: themeColor('--primary', '#667eea'),
    tempBg: themeColor('--accent-ghost', 'rgba(255,107,107,0.08)'),
    powerBg: themeColor('--primary-ghost', 'rgba(102,126,234,0.08)'),
    healthColor: themeColor('--success', '#38ef7d'),
  };

  if (mainChart) {
    mainChart.data.datasets[0].borderColor = colors.tempBorder;
    mainChart.data.datasets[0].backgroundColor = colors.tempBg;
    mainChart.data.datasets[1].borderColor = colors.powerBorder;
    mainChart.data.datasets[1].backgroundColor = colors.powerBg;
    mainChart.update('none');
  }
  if (healthChart) {
    healthChart.data.datasets[0].backgroundColor[0] = colors.healthColor;
    healthChart.update('none');
  }
}

// Initialize charts and start updates
async function init() {
  try {
    // restore theme
    const stored = localStorage.getItem('theme') || 'dark';
    document.body.classList.toggle('theme-light', stored === 'light');
    document.getElementById('themeIcon').className = stored === 'light' ? 'fas fa-sun' : 'fas fa-moon';
    document.getElementById('themeLabel').textContent = stored === 'light' ? 'Light' : 'Dark';

    const history = await fetchHistory();
    if (!history) return;
    const labels = history.timestamps.map(t => new Date(t));

    // compute theme colors
    const colors = {
      tempBorder: themeColor('--accent', '#ff6b6b'),
      powerBorder: themeColor('--primary', '#667eea'),
      tempBg: themeColor('--accent-ghost', 'rgba(255,107,107,0.08)'),
      powerBg: themeColor('--primary-ghost', 'rgba(102,126,234,0.08)'),
      healthColor: themeColor('--success', '#38ef7d'),
    };

    // Create main chart
    const mainCtx = document.getElementById('mainChart').getContext('2d');
    mainChart = createMainChart(mainCtx, labels, history.temperature, history.power, colors);

    // Create health chart
    const healthCtx = document.getElementById('healthChart').getContext('2d');
    healthChart = createHealthChart(healthCtx, {{ health }}, colors.healthColor);

    // make charts theme-aware
    applyChartTheme();

    // theme toggle handler
    document.getElementById('themeToggle').addEventListener('click', () => {
      const isLight = document.body.classList.toggle('theme-light');
      document.getElementById('themeIcon').className = isLight ? 'fas fa-sun' : 'fas fa-moon';
      document.getElementById('themeLabel').textContent = isLight ? 'Light' : 'Dark';
      localStorage.setItem('theme', isLight ? 'light' : 'dark');
      // reapply chart colors
      applyChartTheme();
      // ensure charts redraw after theme change (gives CSS time to settle)
      setTimeout(()=>{ mainChart && mainChart.resize(); healthChart && healthChart.resize(); }, 120);
    });

    // Start live updates
    updateLive();
    setInterval(updateLive, 5000);
    // Responsive: make charts resize correctly on window change
    window.addEventListener('resize', () => {
      if (mainChart) try{ mainChart.resize(); }catch(e){/*ignore*/ }
      if (healthChart) try{ healthChart.resize(); }catch(e){/*ignore*/ }
    });
  } catch (error) {
    console.error('Error initializing charts:', error);
  }
}

// Update live data
async function updateLive() {
  try {
    const data = await fetchData();
    if (!data) return;

    document.getElementById('temp').textContent = data.temperature;
    document.getElementById('power').textContent = data.power;

    const statusElement = document.getElementById('status');
    if (data.downtime == 1) {
      statusElement.innerHTML = '<span class="status-badge status-downtime"><i class="fas fa-exclamation-triangle"></i>Down</span>';
    } else {
      statusElement.innerHTML = '<span class="status-badge status-running"><i class="fas fa-check"></i>Running</span>';
    }

    // Update health chart
    if (healthChart) {
      const healthColor = data.health > 70 ? themeColor('--success', '#38ef7d') : (data.health > 40 ? '#feca57' : themeColor('--accent', '#ff6b6b'));
      healthChart.data.datasets[0].backgroundColor[0] = healthColor;
      healthChart.data.datasets[0].data = [data.health, 100 - data.health];
      healthChart.update('none');
    }

    // Update main chart
    if (mainChart) {
      const now = new Date();
      mainChart.data.labels.push(now);
      mainChart.data.datasets[0].data.push(data.temperature);
      mainChart.data.datasets[1].data.push(data.power);
      if (mainChart.data.labels.length > 60) { 
        mainChart.data.labels.shift(); 
        mainChart.data.datasets[0].data.shift(); 
        mainChart.data.datasets[1].data.shift(); 
      }
      mainChart.update('none');
    }

    updateAlerts(data);
    updateAverages();
  } catch (error) {
    console.error('Error updating live data:', error);
  }
}

// Update alerts display
function updateAlerts(data) {
  const alerts = [];
  const now = new Date().toLocaleTimeString();

  if (data.temperature > 75) {
    alerts.push({ time: now, msg: 'Critical: Overheating risk detected', icon: 'fas fa-temperature-high', severity: 'danger' });
  }
  if (data.power > 1450) {
    alerts.push({ time: now, msg: 'Warning: High power spike detected', icon: 'fas fa-bolt', severity: 'warning' });
  }
  if (data.downtime == 1) {
    alerts.push({ time: now, msg: 'Alert: Machine is offline', icon: 'fas fa-power-off', severity: 'danger' });
  }

  const alertsList = document.getElementById('alertsList');
  alertsList.innerHTML = '';

  if (alerts.length === 0) {
    alertsList.innerHTML = '<div class="alert-item"><div class="alert-icon text-success"><i class="fas fa-check-circle"></i></div><div class="alert-content"><div class="alert-title">All systems operating normally</div></div></div>';
  } else {
    alerts.forEach(alert => {
      const alertDiv = document.createElement('div');
      alertDiv.className = 'alert-item';
      alertDiv.innerHTML = `
        <div class="alert-icon ${alert.severity === 'danger' ? 'text-danger' : 'text-warning'}">
          <i class="${alert.icon}"></i>
        </div>
        <div class="alert-content">
          <div class="alert-title">${alert.msg}</div>
          <div class="alert-time">${alert.time}</div>
        </div>
      `;
      alertsList.appendChild(alertDiv);
    });
  }
}

// Update average values
function updateAverages() {
  if (mainChart && mainChart.data.datasets[0].data.length > 0) {
    const tempData = mainChart.data.datasets[0].data;
    const powerData = mainChart.data.datasets[1].data;
    const avgTemp = Math.round(tempData.reduce((s,v)=>s+v,0)/tempData.length);
    const avgPower = Math.round(powerData.reduce((s,v)=>s+v,0)/powerData.length);
    document.getElementById('avgTemp').textContent = avgTemp + '°C';
    document.getElementById('avgPower').textContent = avgPower + 'W';
  }
}

window.addEventListener('load', init);
</script>
</body>
</html>
""", health=health, temp=data["temperature"], power=data["power"], downtime=data["downtime"])

# -----------------------------
# Enhanced Alerts Page
# -----------------------------
@app.route("/alerts")
def alerts_page():
    # Generate some sample alerts for the page
    sample_alerts = [
        {"time": "13:45:22", "msg": "Critical: Overheating risk detected", "icon": "fas fa-temperature-high", "severity": "danger"},
        {"time": "12:32:15", "msg": "Warning: High power spike detected", "icon": "fas fa-bolt", "severity": "warning"},
        {"time": "11:18:03", "msg": "Alert: Machine was offline", "icon": "fas fa-power-off", "severity": "danger"},
        {"time": "10:05:47", "msg": "Warning: Temperature rising quickly", "icon": "fas fa-temperature-high", "severity": "warning"},
        {"time": "09:27:31", "msg": "Info: Scheduled maintenance approaching", "icon": "fas fa-tools", "severity": "info"}
    ]
    
    return render_template_string("""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Alerts | Digital Twin Portal</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
  <style>
    :root {
      --bg-gradient: linear-gradient(135deg, #0f172a 0%, #0b1220 100%);
      --bg-card: rgba(30, 41, 59, 0.5);
      --primary: #667eea;
      --accent: #ff6b6b;
      --success: #38ef7d;
      --warning: #feca57;
      --info: #54a0ff;
      --muted: rgba(255,255,255,0.85);
      --card-bg: rgba(30, 41, 59, 0.4);
      --glass-border: rgba(255,255,255,0.09);
      --glass-glow: rgba(31, 38, 135, 0.37);
      --text-color: #e6eef8;
      --shadow: 0 10px 40px rgba(2,6,23,0.6);
      --accent-ghost: rgba(255,107,107,0.08);
      --primary-ghost: rgba(102,126,234,0.08);
    }

    body.theme-light {
      --bg-gradient: linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%);
      --bg-card: rgba(255,255,255,0.9);
      --primary: #4f46e5;
      --accent: #e11d48;
      --success: #059669;
      --warning: #f59e0b;
      --info: #3b82f6;
      --muted: rgba(17,24,39,0.75);
      --card-bg: rgba(255,255,255,0.95);
      --glass-border: rgba(15,23,42,0.06);
      --glass-glow: rgba(99,102,241,0.08);
      --text-color: #0b1220;
      --shadow: 0 8px 30px rgba(2,6,23,0.06);
      --accent-ghost: rgba(225,29,72,0.06);
      --primary-ghost: rgba(79,70,229,0.06);
    }

    body {
      background: var(--bg-gradient);
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--text-color);
      margin: 0;
      padding: 0;
      transition: background 0.35s ease, color 0.35s ease;
    }

    /* Maximize space usage with minimal padding */
    .container-fluid { 
      padding: 1rem;
      max-width: 100%;
      width: 100%;
      box-sizing: border-box;
    }

    .dashboard-grid {
      display: grid;
      grid-template-columns: repeat(12, 1fr);
      grid-gap: 1rem;
    }

    /* Card layouts */
    .card-header { display: flex; align-items: center; gap: 10px; }
    .card-header-between { display: flex; align-items: center; justify-content: space-between; }
    .card-title { margin: 0; font-weight: 600; font-size: 1.1rem; }
    .card-subtitle { margin: 0; color: var(--muted); font-size: 0.85rem; }

    .dashboard-card {
      background: var(--card-bg);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      border: 1px solid var(--glass-border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 1rem;
      transition: transform 0.28s ease, box-shadow 0.28s ease;
    }
    .dashboard-card:hover { transform: translateY(-3px); box-shadow: 0 15px 50px rgba(2,6,23,0.15); }
    
    /* Alert list styles */
    .alerts-list-container {
      grid-column: span 12;
    }
    .alerts-full-container {
      display: flex;
      flex-direction: column;
      gap: 12px;
      margin-top: 15px;
    }
    .alert-item { 
      display: flex;
      align-items: center;
      gap: 16px;
      padding: 15px;
      border-radius: 10px;
      background: var(--bg-card);
      transition: transform .2s ease;
    }
    .alert-item:hover { transform: translateX(5px); }
    .alert-icon { 
      font-size: 1.3rem;
      width: 50px;
      height: 50px;
      border-radius: 50%;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .icon-danger {
      background: linear-gradient(135deg, var(--accent), #dd445b);
      color: white;
    }
    .icon-warning {
      background: linear-gradient(135deg, var(--warning), #f7b731);
      color: #463404;
    }
    .icon-info {
      background: linear-gradient(135deg, var(--info), #2e86de);
      color: white;
    }
    .icon-success {
      background: linear-gradient(135deg, var(--success), #1dd6a1);
      color: #072b14;
    }
    .alert-content {
      flex: 1;
    }
    .alert-title {
      font-weight: 600;
      font-size: 1.1rem;
      margin-bottom: 6px;
    }
    .alert-time {
      font-size: 0.85rem;
      color: var(--muted);
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .alert-details {
      margin-left: auto;
      padding-left: 15px;
    }
    .alert-badge {
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 0.75rem;
      font-weight: 600;
      text-transform: uppercase;
    }
    .badge-danger { background: linear-gradient(135deg, var(--accent), #dd445b); color: white; }
    .badge-warning { background: linear-gradient(135deg, var(--warning), #f7b731); color: #463404; }
    .badge-info { background: linear-gradient(135deg, var(--info), #2e86de); color: white; }

    /* Filter container */
    .filters-container {
      grid-column: span 12;
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
      margin-top: 5px;
    }
    .filter-btn {
      padding: 8px 15px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 500;
      cursor: pointer;
      border: 1px solid var(--glass-border);
      background: var(--bg-card);
      color: var(--text-color);
      transition: all 0.2s ease;
    }
    .filter-btn:hover, .filter-btn.active {
      background: var(--primary);
      color: white;
      transform: translateY(-3px);
      box-shadow: 0 8px 20px rgba(2,6,23,0.15);
    }

    /* Text colors */
    .text-success { color: var(--success) !important; }
    .text-danger { color: var(--accent) !important; }
    .text-warning { color: var(--warning) !important; }
    .text-info { color: var(--info) !important; }
    .text-muted { color: var(--muted) !important; }

    /* Header & navigation */
    .dashboard-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 1.25rem;
    }
    .app-brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand-logo {
      width: 40px;
      height: 40px;
      border-radius: 10px;
      background: rgba(102,126,234,0.2);
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--primary);
      font-size: 1.2rem;
    }
    .brand-text h1 {
      font-size: 1.5rem;
      margin: 0;
      background: linear-gradient(135deg, var(--primary), #7c5cff);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      font-weight: 700;
    }
    .brand-text p {
      margin: 0;
      font-size: 0.8rem;
      color: var(--muted);
    }
    
    .nav-actions {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .nav-btn {
      background: transparent;
      border: 1px solid var(--glass-border);
      color: var(--text-color);
      padding: 8px 12px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      text-decoration: none;
      transition: all 0.2s ease;
    }
    .nav-btn:hover { 
      transform: translateY(-3px); 
      box-shadow: 0 8px 30px rgba(2,6,23,0.08); 
      text-decoration: none; 
    }
    .nav-btn.active {
      background: var(--primary);
      color: white;
    }
    .nav-btn-icon {
      font-size: 0.9rem;
    }
    .nav-btn-text {
      font-size: 0.85rem;
      font-weight: 500;
    }

    /* Theme toggle */
    .theme-toggle {
      background: rgba(255,255,255,0.06);
      border: 1px solid var(--glass-border);
      color: var(--text-color);
      padding: 8px 12px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      transition: all 0.25s ease;
    }
    .theme-toggle:hover { 
      transform: translateY(-3px); 
      box-shadow: 0 8px 30px rgba(2,6,23,0.08);
    }

    /* Footer */
    .dashboard-footer {
      text-align: center;
      padding: 15px 0 5px;
    }
    .footer-text {
      color: var(--muted);
      font-size: 0.8rem;
    }

    /* Summary cards */
    .alert-summary-card {
      grid-column: span 3;
    }
    @media (max-width: 1200px) {
      .alert-summary-card {
        grid-column: span 6;
      }
    }
    @media (max-width: 768px) {
      .alert-summary-card {
        grid-column: span 12;
      }
      .dashboard-grid {
        display: flex;
        flex-direction: column;
      }
      .dashboard-header {
        flex-direction: column;
        align-items: flex-start;
        gap: 15px;
      }
      .nav-actions {
        width: 100%;
        justify-content: flex-end;
      }
      .nav-btn-text {
        display: none;
      }
    }
  </style>
</head>
<body>
<div class="container-fluid">
  <!-- Header -->
  <div class="dashboard-header">
    <div class="app-brand">
      <div class="brand-logo">
        <i class="fas fa-microchip"></i>
      </div>
      <div class="brand-text">
        <h1>Digital Twin Portal</h1>
        <p>Low Cost Digital Twin Development for SMEs</p>
      </div>
    </div>

    <div class="nav-actions">
      <div id="themeToggle" class="theme-toggle" title="Toggle theme">
        <i id="themeIcon" class="fas fa-moon"></i>
        <span id="themeLabel" class="nav-btn-text">Dark</span>
      </div>
      <a href="/" class="nav-btn" title="Dashboard">
        <i class="fas fa-tachometer-alt nav-btn-icon"></i>
        <span class="nav-btn-text">Dashboard</span>
      </a>
      <a href="/alerts" class="nav-btn active" title="Alerts">
        <i class="fas fa-exclamation-triangle nav-btn-icon"></i>
        <span class="nav-btn-text">Alerts</span>
      </a>
      <a href="/reports" class="nav-btn" title="Reports">
        <i class="fas fa-chart-bar nav-btn-icon"></i>
        <span class="nav-btn-text">Reports</span>
      </a>
    </div>
  </div>

  <!-- Dashboard Grid -->
  <div class="dashboard-grid">
    <!-- Alert Summary Cards -->
    <div class="dashboard-card alert-summary-card">
      <div class="card-header-between">
        <div class="card-header">
          <div class="icon-box icon-danger">
            <i class="fas fa-exclamation-circle"></i>
          </div>
          <div>
            <h2 class="card-title">Critical Alerts</h2>
          </div>
        </div>
        <div class="alert-badge badge-danger">2</div>
      </div>
      <div class="text-center mt-4">
        <div style="font-size: 3rem; font-weight: 700;">2</div>
        <p class="card-subtitle mt-2">Alerts requiring immediate action</p>
      </div>
    </div>

    <div class="dashboard-card alert-summary-card">
      <div class="card-header-between">
        <div class="card-header">
          <div class="icon-box icon-warning">
            <i class="fas fa-exclamation-triangle"></i>
          </div>
          <div>
            <h2 class="card-title">Warnings</h2>
          </div>
        </div>
        <div class="alert-badge badge-warning">2</div>
      </div>
      <div class="text-center mt-4">
        <div style="font-size: 3rem; font-weight: 700;">2</div>
        <p class="card-subtitle mt-2">Alerts requiring attention</p>
      </div>
    </div>

    <div class="dashboard-card alert-summary-card">
      <div class="card-header-between">
        <div class="card-header">
          <div class="icon-box icon-info">
            <i class="fas fa-info-circle"></i>
          </div>
          <div>
            <h2 class="card-title">Information</h2>
          </div>
        </div>
        <div class="alert-badge badge-info">1</div>
      </div>
      <div class="text-center mt-4">
        <div style="font-size: 3rem; font-weight: 700;">1</div>
        <p class="card-subtitle mt-2">General information alerts</p>
      </div>
    </div>

    <div class="dashboard-card alert-summary-card">
      <div class="card-header-between">
        <div class="card-header">
          <div class="icon-box icon-success">
            <i class="fas fa-check-circle"></i>
          </div>
          <div>
            <h2 class="card-title">Resolved</h2>
          </div>
        </div>
        <div class="alert-badge" style="background: linear-gradient(135deg, var(--success), #1dd6a1); color: #072b14;">12</div>
      </div>
      <div class="text-center mt-4">
        <div style="font-size: 3rem; font-weight: 700;">12</div>
        <p class="card-subtitle mt-2">Alerts resolved in the last 24h</p>
      </div>
    </div>

    <!-- Alert Filters -->
    <div class="dashboard-card filters-container">
      <div>Filter by:</div>
      <button class="filter-btn active">All Alerts (5)</button>
      <button class="filter-btn">Critical (2)</button>
      <button class="filter-btn">Warnings (2)</button>
      <button class="filter-btn">Information (1)</button>
      <button class="filter-btn">Last 24h</button>
    </div>
    
    <!-- Alert List -->
    <div class="dashboard-card alerts-list-container">
      <div class="card-header">
        <div class="icon-box icon-danger">
          <i class="fas fa-bell"></i>
        </div>
        <div>
          <h2 class="card-title">Active Alerts</h2>
          <p class="card-subtitle">All system notifications requiring attention</p>
        </div>
      </div>
      
      <div class="alerts-full-container">
        {% for alert in alerts %}
        <div class="alert-item">
          <div class="alert-icon icon-{{ alert.severity }}">
            <i class="{{ alert.icon }}"></i>
          </div>
          <div class="alert-content">
            <div class="alert-title">{{ alert.msg }}</div>
            <div class="alert-time">
              <i class="far fa-clock"></i> {{ alert.time }}
            </div>
          </div>
          <div class="alert-details">
            <div class="alert-badge badge-{{ alert.severity }}">{{ alert.severity }}</div>
          </div>
        </div>
        {% endfor %}
      </div>
    </div>
  </div>
  
  <!-- Footer -->
  <div class="dashboard-footer">
    <div class="footer-text">
      <i class="fas fa-cog me-2"></i>
      Prototype — Low Cost Digital Twin Development for Small &amp; Medium Enterprises
    </div>
  </div>
</div>

<script>
document.addEventListener('DOMContentLoaded', function() {
  // Theme toggle functionality
  function initTheme() {
    const stored = localStorage.getItem('theme') || 'dark';
    document.body.classList.toggle('theme-light', stored === 'light');
    document.getElementById('themeIcon').className = stored === 'light' ? 'fas fa-sun' : 'fas fa-moon';
    document.getElementById('themeLabel').textContent = stored === 'light' ? 'Light' : 'Dark';
  }

  // Initialize theme
  initTheme();

  // Handle theme toggle
  document.getElementById('themeToggle').addEventListener('click', function() {
    const isLight = document.body.classList.toggle('theme-light');
    document.getElementById('themeIcon').className = isLight ? 'fas fa-sun' : 'fas fa-moon';
    document.getElementById('themeLabel').textContent = isLight ? 'Light' : 'Dark';
    localStorage.setItem('theme', isLight ? 'light' : 'dark');
  });

  // Add click event for filter buttons
  const filterBtns = document.querySelectorAll('.filter-btn');
  filterBtns.forEach(btn => {
    btn.addEventListener('click', function() {
      filterBtns.forEach(b => b.classList.remove('active'));
      this.classList.add('active');
    });
  });
});
</script>
</body>
</html>
""", alerts=sample_alerts)

# -----------------------------
# Enhanced Reports Page
# -----------------------------
@app.route("/reports")
def reports_page():
    # Sample report data
    report = {
        "energy_used": 120,
        "energy_wasted": 15,
        "downtime_hours": 2,
        "efficiency": 85,
        "peak_power": 1580,
        "avg_temp": 68,
        "weekly_comparison": [
            {"day": "Monday", "power": 110, "temp": 65},
            {"day": "Tuesday", "power": 115, "temp": 67},
            {"day": "Wednesday", "power": 120, "temp": 68},
            {"day": "Thursday", "power": 118, "temp": 70},
            {"day": "Friday", "power": 125, "temp": 71}
        ]
    }
    
    return render_template_string("""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Reports | Digital Twin Portal</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
  <style>
    :root {
      --bg-gradient: linear-gradient(135deg, #0f172a 0%, #0b1220 100%);
      --bg-card: rgba(30, 41, 59, 0.5);
      --primary: #667eea;
      --accent: #ff6b6b;
      --success: #38ef7d;
      --warning: #feca57;
      --info: #54a0ff;
      --muted: rgba(255,255,255,0.85);
      --card-bg: rgba(30, 41, 59, 0.4);
      --glass-border: rgba(255,255,255,0.09);
      --glass-glow: rgba(31, 38, 135, 0.37);
      --text-color: #e6eef8;
      --shadow: 0 10px 40px rgba(2,6,23,0.6);
      --accent-ghost: rgba(255,107,107,0.08);
      --primary-ghost: rgba(102,126,234,0.08);
      --chart-bg: rgba(30, 41, 59, 0.7);
    }

    body.theme-light {
      --bg-gradient: linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%);
      --bg-card: rgba(255,255,255,0.9);
      --primary: #4f46e5;
      --accent: #e11d48;
      --success: #059669;
      --warning: #f59e0b;
      --info: #3b82f6;
      --muted: rgba(17,24,39,0.75);
      --card-bg: rgba(255,255,255,0.95);
      --glass-border: rgba(15,23,42,0.06);
      --glass-glow: rgba(99,102,241,0.08);
      --text-color: #0b1220;
      --shadow: 0 8px 30px rgba(2,6,23,0.06);
      --accent-ghost: rgba(225,29,72,0.06);
      --primary-ghost: rgba(79,70,229,0.06);
      --chart-bg: rgba(255,255,255,0.95);
    }

    body {
      background: var(--bg-gradient);
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--text-color);
      margin: 0;
      padding: 0;
      transition: background 0.35s ease, color 0.35s ease;
    }

    /* Maximize space usage with minimal padding */
    .container-fluid { 
      padding: 1rem;
      max-width: 100%;
      width: 100%;
      box-sizing: border-box;
    }

    .dashboard-grid {
      display: grid;
      grid-template-columns: repeat(12, 1fr);
      grid-gap: 1rem;
    }

    /* Card layouts */
    .card-header { display: flex; align-items: center; gap: 10px; }
    .card-header-between { display: flex; align-items: center; justify-content: space-between; }
    .card-title { margin: 0; font-weight: 600; font-size: 1.1rem; }
    .card-subtitle { margin: 0; color: var(--muted); font-size: 0.85rem; }

    .dashboard-card {
      background: var(--card-bg);
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      border: 1px solid var(--glass-border);
      border-radius: 12px;
      box-shadow: var(--shadow);
      padding: 1rem;
      transition: transform 0.28s ease, box-shadow 0.28s ease;
    }
    .dashboard-card:hover { transform: translateY(-3px); box-shadow: 0 15px 50px rgba(2,6,23,0.15); }

    /* Chart sections */
    .chart-card { grid-column: span 6; }
    .chart-container {
      background: var(--chart-bg);
      border-radius: 8px; 
      padding: 15px;
      margin-top: 10px;
      height: 300px;
      color: var(--text-color);
    }

    /* Summary section */
    .summary-card { grid-column: span 3; }
    
    .metric-item {
      background: var(--bg-card);
      border-radius: 10px;
      padding: 15px;
      text-align: center;
      margin-bottom: 15px;
    }
    .metric-value { 
      font-size: 1.75rem; 
      font-weight: 700; 
      margin: 8px 0 5px;
    }
    .metric-label {
      font-size: 0.8rem;
      color: var(--muted);
    }

    /* Recommendation section */
    .recommendations-card { grid-column: span 6; }
    .recommendation-item {
      display: flex;
      align-items: center;
      gap: 15px;
      padding: 15px;
      border-radius: 8px;
      background: var(--bg-card);
      margin-bottom: 12px;
      transition: transform .2s ease;
    }
    .recommendation-item:hover { transform: translateX(5px); }
    
    .recommendation-icon {
      width: 42px;
      height: 42px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: white;
      flex-shrink: 0;
    }
    .icon-energy { background: linear-gradient(135deg, var(--success), #1dd6a1); }
    .icon-maintenance { background: linear-gradient(135deg, var(--info), #2e86de); }
    .icon-temp { background: linear-gradient(135deg, var(--accent), #dd445b); }
    .icon-efficiency { background: linear-gradient(135deg, #fad961 0%, #f76b1c 100%); }
    
    .recommendation-content {
      flex: 1;
    }
    .recommendation-title {
      font-weight: 500;
      margin-bottom: 5px;
    }
    .recommendation-desc {
      font-size: 0.85rem;
      color: var(--muted);
    }

    /* Energy distribution doughnut */
    .distribution-card { grid-column: span 6; }
    .distribution-legend {
      display: flex;
      justify-content: center;
      gap: 20px;
      flex-wrap: wrap;
      margin-top: 15px;
    }
    .legend-item {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .legend-color {
      width: 12px;
      height: 12px;
      border-radius: 3px;
    }
    .legend-text {
      font-size: 0.85rem;
    }

    /* Text styles & icons */
    .icon-box {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: white;
    }
    .icon-chart { background: linear-gradient(135deg, var(--primary), #7c5cff); }
    .icon-energy { background: linear-gradient(135deg, var(--success), #1dd6a1); }
    .icon-efficiency { background: linear-gradient(135deg, var(--warning), #f7b731); }
    .icon-reports { background: linear-gradient(135deg, #fad961 0%, #f76b1c 100%); }
    
    .text-success { color: var(--success) !important; }
    .text-danger { color: var(--accent) !important; }
    .text-warning { color: var(--warning) !important; }
    .text-info { color: var(--info) !important; }
    .text-muted { color: var(--muted) !important; }

    /* Header & navigation */
    .dashboard-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 1.25rem;
    }
    .app-brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand-logo {
      width: 40px;
      height: 40px;
      border-radius: 10px;
      background: rgba(102,126,234,0.2);
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--primary);
      font-size: 1.2rem;
    }
    .brand-text h1 {
      font-size: 1.5rem;
      margin: 0;
      background: linear-gradient(135deg, var(--primary), #7c5cff);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      font-weight: 700;
    }
    .brand-text p {
      margin: 0;
      font-size: 0.8rem;
      color: var(--muted);
    }
    
    .nav-actions {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .nav-btn {
      background: transparent;
      border: 1px solid var(--glass-border);
      color: var(--text-color);
      padding: 8px 12px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      text-decoration: none;
      transition: all 0.2s ease;
    }
    .nav-btn:hover { 
      transform: translateY(-3px); 
      box-shadow: 0 8px 30px rgba(2,6,23,0.08); 
      text-decoration: none; 
    }
    .nav-btn.active {
      background: var(--primary);
      color: white;
    }
    .nav-btn-icon {
      font-size: 0.9rem;
    }
    .nav-btn-text {
      font-size: 0.85rem;
      font-weight: 500;
    }

    /* Live badge */
    .badge-live {
      padding: 5px 10px;
      border-radius: 999px;
      background: linear-gradient(90deg,var(--success),#22c55e);
      color: #072b14;
      font-size: 0.75rem;
      font-weight: 600;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }
    .badge-live i {
      font-size: 0.6rem;
    }

    /* Theme toggle */
    .theme-toggle {
      background: rgba(255,255,255,0.06);
      border: 1px solid var(--glass-border);
      color: var(--text-color);
      padding: 8px 12px;
      border-radius: 8px;
      display: inline-flex;
      align-items: center;
      gap: 8px;
      cursor: pointer;
      transition: all 0.25s ease;
    }
    .theme-toggle:hover { 
      transform: translateY(-3px); 
      box-shadow: 0 8px 30px rgba(2,6,23,0.08);
    }

    /* Footer */
    .dashboard-footer {
      text-align: center;
      padding: 15px 0 5px;
    }
    .footer-text {
      color: var(--muted);
      font-size: 0.8rem;
    }

    /* Time filters */
    .time-filter {
      grid-column: span 12;
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
    }
    .time-btn {
      padding: 8px 15px;
      border-radius: 999px;
      font-size: 0.85rem;
      font-weight: 500;
      cursor: pointer;
      border: 1px solid var(--glass-border);
      background: var(--bg-card);
      color: var(--text-color);
      transition: all 0.2s ease;
    }
    .time-btn:hover, .time-btn.active {
      background: var(--primary);
      color: white;
      transform: translateY(-3px);
      box-shadow: 0 8px 20px rgba(2,6,23,0.15);
    }

    /* Responsive adjustments */
    @media (max-width: 1200px) {
      .summary-card { grid-column: span 6; }
      .chart-card { grid-column: span 6; }
      .distribution-card { grid-column: span 6; }
      .recommendations-card { grid-column: span 6; }
    }

    @media (max-width: 992px) {
      .summary-card { grid-column: span 6; }
      .chart-card { grid-column: span 6; }
      .distribution-card { grid-column: span 12; }
      .recommendations-card { grid-column: span 12; }
      .brand-text p { display: none; }
    }

    @media (max-width: 768px) {
      .dashboard-grid {
        display: flex;
        flex-direction: column;
      }
      .dashboard-header {
        flex-direction: column;
        align-items: flex-start;
        gap: 15px;
      }
      .nav-actions {
        width: 100%;
        justify-content: flex-end;
      }
      .nav-btn-text {
        display: none;
      }
    }
  </style>
</head>
<body>
<div class="container-fluid">
  <!-- Header -->
  <div class="dashboard-header">
    <div class="app-brand">
      <div class="brand-logo">
        <i class="fas fa-microchip"></i>
      </div>
      <div class="brand-text">
        <h1>Digital Twin Portal</h1>
        <p>Low Cost Digital Twin Development for SMEs</p>
      </div>
    </div>

    <div class="nav-actions">
      <div id="themeToggle" class="theme-toggle" title="Toggle theme">
        <i id="themeIcon" class="fas fa-moon"></i>
        <span id="themeLabel" class="nav-btn-text">Dark</span>
      </div>
      <a href="/" class="nav-btn" title="Dashboard">
        <i class="fas fa-tachometer-alt nav-btn-icon"></i>
        <span class="nav-btn-text">Dashboard</span>
      </a>
      <a href="/alerts" class="nav-btn" title="Alerts">
        <i class="fas fa-exclamation-triangle nav-btn-icon"></i>
        <span class="nav-btn-text">Alerts</span>
      </a>
      <a href="/reports" class="nav-btn active" title="Reports">
        <i class="fas fa-chart-bar nav-btn-icon"></i>
        <span class="nav-btn-text">Reports</span>
      </a>
    </div>
  </div>

  <!-- Time filter -->
  <div class="dashboard-card time-filter mb-3">
    <div>Time period:</div>
    <button class="time-btn active">Today</button>
    <button class="time-btn">This Week</button>
    <button class="time-btn">This Month</button>
    <button class="time-btn">Last 30 Days</button>
    <button class="time-btn">Custom Range</button>
  </div>

  <!-- Dashboard Grid -->
  <div class="dashboard-grid">
    <!-- Summary Cards -->
    <div class="dashboard-card summary-card">
      <div class="card-header">
        <div class="icon-box icon-energy">
          <i class="fas fa-bolt"></i>
        </div>
        <div>
          <h2 class="card-title">Energy Metrics</h2>
        </div>
      </div>
      
      <div class="mt-3">
        <div class="metric-item">
          <div class="metric-label">Total Energy Used</div>
          <div class="metric-value">{{ r.energy_used }} <small>kWh</small></div>
          <small class="text-success"><i class="fas fa-arrow-down"></i> 5% from yesterday</small>
        </div>
        
        <div class="metric-item">
          <div class="metric-label">Energy Wasted</div>
          <div class="metric-value">{{ r.energy_wasted }} <small>kWh</small></div>
          <small class="text-danger"><i class="fas fa-arrow-up"></i> 12% from yesterday</small>
        </div>
        
        <div class="metric-item">
          <div class="metric-label">Peak Power</div>
          <div class="metric-value">{{ r.peak_power }} <small>W</small></div>
          <small class="text-warning"><i class="fas fa-minus"></i> Same as yesterday</small>
        </div>
      </div>
    </div>
    
    <div class="dashboard-card summary-card">
      <div class="card-header">
        <div class="icon-box icon-efficiency">
          <i class="fas fa-tachometer-alt"></i>
        </div>
        <div>
          <h2 class="card-title">Performance Metrics</h2>
        </div>
      </div>
      
      <div class="mt-3">
        <div class="metric-item">
          <div class="metric-label">Machine Efficiency</div>
          <div class="metric-value">{{ r.efficiency }}<small>%</small></div>
          <small class="text-success"><i class="fas fa-arrow-up"></i> 3% from yesterday</small>
        </div>
        
        <div class="metric-item">
          <div class="metric-label">Downtime</div>
          <div class="metric-value">{{ r.downtime_hours }} <small>hours</small></div>
          <small class="text-warning"><i class="fas fa-minus"></i> Same as yesterday</small>
        </div>
        
        <div class="metric-item">
          <div class="metric-label">Average Temperature</div>
          <div class="metric-value">{{ r.avg_temp }}<small>°C</small></div>
          <small class="text-success"><i class="fas fa-arrow-down"></i> 2°C from yesterday</small>
        </div>
      </div>
    </div>

    <!-- Power Consumption Chart -->
    <div class="dashboard-card chart-card">
      <div class="card-header">
        <div class="icon-box icon-chart">
          <i class="fas fa-chart-line"></i>
        </div>
        <div>
          <h2 class="card-title">Power Consumption Trend</h2>
          <p class="card-subtitle">Weekly power usage pattern</p>
        </div>
      </div>
      
      <div class="chart-container">
        <canvas id="powerChart"></canvas>
      </div>
    </div>
    
    <!-- Temperature Chart -->
    <div class="dashboard-card chart-card">
      <div class="card-header">
        <div class="icon-box icon-chart">
          <i class="fas fa-thermometer-half"></i>
        </div>
        <div>
          <h2 class="card-title">Temperature Trend</h2>
          <p class="card-subtitle">Weekly temperature pattern</p>
        </div>
      </div>
      
      <div class="chart-container">
        <canvas id="tempChart"></canvas>
      </div>
    </div>
    
    <!-- Energy Distribution -->
    <div class="dashboard-card distribution-card">
      <div class="card-header">
        <div class="icon-box icon-energy">
          <i class="fas fa-chart-pie"></i>
        </div>
        <div>
          <h2 class="card-title">Energy Distribution</h2>
          <p class="card-subtitle">Breakdown of energy consumption</p>
        </div>
      </div>
      
      <div class="chart-container">
        <canvas id="energyChart"></canvas>
      </div>
      
      <div class="distribution-legend">
        <div class="legend-item">
          <div class="legend-color" style="background: #38ef7d"></div>
          <div class="legend-text">Productive Energy</div>
        </div>
        <div class="legend-item">
          <div class="legend-color" style="background: #ff6b6b"></div>
          <div class="legend-text">Wasted Energy</div>
        </div>
        <div class="legend-item">
          <div class="legend-color" style="background: #feca57"></div>
          <div class="legend-text">Idle Energy</div>
        </div>
      </div>
    </div>
    
    <!-- Recommendations -->
    <div class="dashboard-card recommendations-card">
      <div class="card-header">
        <div class="icon-box icon-reports">
          <i class="fas fa-lightbulb"></i>
        </div>
        <div>
          <h2 class="card-title">Recommendations</h2>
          <p class="card-subtitle">Suggestions to improve performance</p>
        </div>
      </div>
      
      <div class="mt-3">
        <div class="recommendation-item">
          <div class="recommendation-icon icon-energy">
            <i class="fas fa-bolt"></i>
          </div>
          <div class="recommendation-content">
            <div class="recommendation-title">Reduce peak hour operations</div>
            <div class="recommendation-desc">Shift 25% of operations outside peak hours to save 15% energy costs</div>
          </div>
        </div>
        
        <div class="recommendation-item">
          <div class="recommendation-icon icon-maintenance">
            <i class="fas fa-wrench"></i>
          </div>
          <div class="recommendation-content">
            <div class="recommendation-title">Schedule preventive maintenance</div>
            <div class="recommendation-desc">Next scheduled maintenance due in 12 days - plan for 4 hour downtime</div>
          </div>
        </div>
        
        <div class="recommendation-item">
          <div class="recommendation-icon icon-temp">
            <i class="fas fa-thermometer-half"></i>
          </div>
          <div class="recommendation-content">
            <div class="recommendation-title">Temperature anomaly detected</div>
            <div class="recommendation-desc">Investigate temperature fluctuations in the afternoon shift</div>
          </div>
        </div>
        
        <div class="recommendation-item">
          <div class="recommendation-icon icon-efficiency">
            <i class="fas fa-tachometer-alt"></i>
          </div>
          <div class="recommendation-content">
            <div class="recommendation-title">Efficiency improvement possible</div>
            <div class="recommendation-desc">Current efficiency (85%) is above industry average (78%)</div>
          </div>
        </div>
      </div>
    </div>
  </div>
  
  <!-- Footer -->
  <div class="dashboard-footer">
    <div class="footer-text">
      <i class="fas fa-cog me-2"></i>
      Prototype — Low Cost Digital Twin Development for Small &amp; Medium Enterprises
    </div>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script>
document.addEventListener('DOMContentLoaded', function() {
  // Theme toggle functionality
  function initTheme() {
    const stored = localStorage.getItem('theme') || 'dark';
    document.body.classList.toggle('theme-light', stored === 'light');
    document.getElementById('themeIcon').className = stored === 'light' ? 'fas fa-sun' : 'fas fa-moon';
    document.getElementById('themeLabel').textContent = stored === 'light' ? 'Light' : 'Dark';
  }

  // Initialize theme
  initTheme();

  // Handle theme toggle
  document.getElementById('themeToggle').addEventListener('click', function() {
    const isLight = document.body.classList.toggle('theme-light');
    document.getElementById('themeIcon').className = isLight ? 'fas fa-sun' : 'fas fa-moon';
    document.getElementById('themeLabel').textContent = isLight ? 'Light' : 'Dark';
    localStorage.setItem('theme', isLight ? 'light' : 'dark');
    
    // Update chart colors
    updateChartColors();
  });

  // Add click event for time filter buttons
  const timeBtns = document.querySelectorAll('.time-btn');
  timeBtns.forEach(btn => {
    btn.addEventListener('click', function() {
      timeBtns.forEach(b => b.classList.remove('active'));
      this.classList.add('active');
    });
  });

  // Helper to get theme colors
  function themeColor(varName, fallback) {
    const v = getComputedStyle(document.body).getPropertyValue(varName);
    return (v && v.trim()) || fallback;
  }

  // Set up charts
  let powerChart, tempChart, energyChart;
  
  function setupCharts() {
    // Set up power consumption chart
    const powerCtx = document.getElementById('powerChart').getContext('2d');
    const days = {{ r.weekly_comparison|tojson }}.map(item => item.day);
    const powers = {{ r.weekly_comparison|tojson }}.map(item => item.power);
    
    powerChart = new Chart(powerCtx, {
      type: 'bar',
      data: {
        labels: days,
        datasets: [{
          label: 'Power Consumption (kWh)',
          data: powers,
          backgroundColor: themeColor('--primary-ghost', 'rgba(102,126,234,0.2)'),
          borderColor: themeColor('--primary', '#667eea'),
          borderWidth: 2
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: false,
            grid: {
              color: 'rgba(255,255,255,0.05)'
            },
            ticks: {
              color: themeColor('--text-color', '#e6eef8')
            }
          },
          x: {
            grid: {
              display: false
            },
            ticks: {
              color: themeColor('--text-color', '#e6eef8')
            }
          }
        },
        plugins: {
          legend: {
            labels: {
              color: themeColor('--text-color', '#e6eef8')
            }
          }
        }
      }
    });
    
    // Set up temperature chart
    const tempCtx = document.getElementById('tempChart').getContext('2d');
    const temps = {{ r.weekly_comparison|tojson }}.map(item => item.temp);
    
    tempChart = new Chart(tempCtx, {
      type: 'line',
      data: {
        labels: days,
        datasets: [{
          label: 'Temperature (°C)',
          data: temps,
          backgroundColor: themeColor('--accent-ghost', 'rgba(255,107,107,0.2)'),
          borderColor: themeColor('--accent', '#ff6b6b'),
          tension: 0.4,
          fill: true,
          borderWidth: 2
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: false,
            grid: {
              color: 'rgba(255,255,255,0.05)'
            },
            ticks: {
              color: themeColor('--text-color', '#e6eef8')
            }
          },
          x: {
            grid: {
              display: false
            },
            ticks: {
              color: themeColor('--text-color', '#e6eef8')
            }
          }
        },
        plugins: {
          legend: {
            labels: {
              color: themeColor('--text-color', '#e6eef8')
            }
          }
        }
      }
    });
    
    // Set up energy distribution chart
    const energyCtx = document.getElementById('energyChart').getContext('2d');
    
    energyChart = new Chart(energyCtx, {
      type: 'doughnut',
      data: {
        labels: ['Productive Energy', 'Wasted Energy', 'Idle Energy'],
        datasets: [{
          data: [{{ r.energy_used - r.energy_wasted }}, {{ r.energy_wasted }}, 25],
          backgroundColor: [
            themeColor('--success', '#38ef7d'),
            themeColor('--accent', '#ff6b6b'),
            themeColor('--warning', '#feca57')
          ],
          borderWidth: 0
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            display: false,
            position: 'bottom',
            labels: {
              padding: 20,
              usePointStyle: true,
              color: themeColor('--text-color', '#e6eef8')
            }
          }
        }
      }
    });
  }
  
  // Update chart colors when theme changes
  function updateChartColors() {
    if (powerChart) {
      powerChart.data.datasets[0].backgroundColor = themeColor('--primary-ghost', 'rgba(102,126,234,0.2)');
      powerChart.data.datasets[0].borderColor = themeColor('--primary', '#667eea');
      powerChart.options.scales.y.ticks.color = themeColor('--text-color', '#e6eef8');
      powerChart.options.scales.x.ticks.color = themeColor('--text-color', '#e6eef8');
      powerChart.options.plugins.legend.labels.color = themeColor('--text-color', '#e6eef8');
      powerChart.update();
    }
    
    if (tempChart) {
      tempChart.data.datasets[0].backgroundColor = themeColor('--accent-ghost', 'rgba(255,107,107,0.2)');
      tempChart.data.datasets[0].borderColor = themeColor('--accent', '#ff6b6b');
      tempChart.options.scales.y.ticks.color = themeColor('--text-color', '#e6eef8');
      tempChart.options.scales.x.ticks.color = themeColor('--text-color', '#e6eef8');
      tempChart.options.plugins.legend.labels.color = themeColor('--text-color', '#e6eef8');
      tempChart.update();
    }
    
    if (energyChart) {
      energyChart.data.datasets[0].backgroundColor = [
        themeColor('--success', '#38ef7d'),
        themeColor('--accent', '#ff6b6b'),
        themeColor('--warning', '#feca57')
      ];
      energyChart.options.plugins.legend.labels.color = themeColor('--text-color', '#e6eef8');
      energyChart.update();
    }
  }
  
  // Initialize charts
  setupCharts();
});
</script>
</body>
</html>
""", r=report)

# -----------------------------
# API Endpoints
# -----------------------------
@app.route("/api/data")
def api_data():
    d = get_latest_data()
    d["health"] = calculate_health(d)
    return jsonify(d)

@app.route("/api/history")
def api_history():
    return jsonify(generate_history(60))

# -----------------------------
# Run
# -----------------------------
if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=True, threaded=True)