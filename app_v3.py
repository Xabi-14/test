from flask import Flask, render_template_string, jsonify
import random, time, os

app = Flask(__name__)

# -----------------------------
# Data generator functions
# -----------------------------
def get_latest_data():
    return {
        "temperature": random.randint(50, 85),
        "power": random.randint(400, 1600),
        "downtime": random.choice([0, 0, 1]),  # mostly running
    }

def calculate_health(data):
    score = 100
    if data["temperature"] > 75: score -= 30
    elif data["temperature"] > 70: score -= 15
    if data["power"] > 1400: score -= 25
    elif data["power"] > 1200: score -= 10
    if data["downtime"] == 1: score -= 35
    return max(score, 0)

def generate_history(points=60):
    now = int(time.time())
    return {
        "timestamps": [(now - (points - i) * 60) * 1000 for i in range(points)],
        "temperature": [random.randint(50, 85) for _ in range(points)],
        "power": [random.randint(400, 1600) for _ in range(points)],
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
  <title>Digital Twin Portal | SME Manufacturing</title>
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
  <style>
    * { box-sizing: border-box; }
    
    body { 
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #333;
      margin: 0;
      padding: 0;
    }

    .glass-card {
      background: rgba(255, 255, 255, 0.15);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: 1px solid rgba(255, 255, 255, 0.2);
      border-radius: 20px;
      box-shadow: 0 8px 32px rgba(31, 38, 135, 0.37);
      transition: all 0.3s ease;
    }

    .glass-card:hover {
      transform: translateY(-5px);
      box-shadow: 0 15px 45px rgba(31, 38, 135, 0.5);
    }

    .header-card {
      background: rgba(255, 255, 255, 0.95);
      backdrop-filter: blur(20px);
      -webkit-backdrop-filter: blur(20px);
      border: none;
      border-radius: 20px;
      box-shadow: 0 10px 40px rgba(0, 0, 0, 0.1);
    }

    .nav-btn {
      background: rgba(255, 255, 255, 0.2);
      border: 1px solid rgba(255, 255, 255, 0.3);
      color: white;
      padding: 10px 20px;
      border-radius: 50px;
      text-decoration: none;
      font-weight: 600;
      transition: all 0.3s ease;
      backdrop-filter: blur(10px);
      -webkit-backdrop-filter: blur(10px);
      margin-left: 10px;
    }

    .nav-btn:hover {
      background: rgba(255, 255, 255, 0.3);
      color: white;
      transform: translateY(-2px);
      box-shadow: 0 5px 20px rgba(0, 0, 0, 0.2);
    }

    .metric-value {
      font-size: 2rem;
      font-weight: 800;
      color: white;
    }

    .status-badge {
      padding: 8px 16px;
      border-radius: 50px;
      font-size: 0.8rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.5px;
      box-shadow: 0 4px 15px rgba(0, 0, 0, 0.1);
    }

    .status-running {
      background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
      color: white;
    }

    .status-downtime {
      background: linear-gradient(135deg, #ff6b6b 0%, #ee5a52 100%);
      color: white;
    }

    .pulse {
      animation: pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
    }

    @keyframes pulse {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.7; }
    }

    .chart-container {
      background: rgba(255, 255, 255, 0.95);
      border-radius: 15px;
      padding: 20px;
    }

    .alert-item {
      background: rgba(255, 255, 255, 0.9);
      border-left: 4px solid #ff6b6b;
      border-radius: 10px;
      padding: 15px;
      margin-bottom: 10px;
      box-shadow: 0 3px 15px rgba(0, 0, 0, 0.1);
      transition: all 0.3s ease;
    }

    .alert-item:hover {
      transform: translateX(5px);
      box-shadow: 0 5px 25px rgba(0, 0, 0, 0.15);
    }

    .icon-wrapper {
      width: 50px;
      height: 50px;
      border-radius: 15px;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 1.5rem;
      color: white;
      margin-bottom: 15px;
    }

    .health-icon { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }
    .temp-icon { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }
    .power-icon { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); }

    .gradient-text {
      background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }

    @media (max-width: 768px) {
      .metric-value { font-size: 1.5rem; }
      .nav-btn { margin-left: 5px; padding: 8px 15px; }
    }
  </style>
</head>
<body>
<div class="container-fluid px-4 py-4">
  <!-- Header -->
  <div class="header-card p-4 mb-4">
    <div class="row align-items-center">
      <div class="col-md-8">
        <h1 class="gradient-text mb-1 fw-bold">Digital Twin Portal</h1>
        <p class="text-muted mb-0">Low Cost Digital Twin Development for SMEs</p>
      </div>
      <div class="col-md-4 text-end">
        <a href="/alerts" class="nav-btn">
          <i class="fas fa-exclamation-triangle me-2"></i>Alerts
        </a>
        <a href="/reports" class="nav-btn">
          <i class="fas fa-chart-bar me-2"></i>Reports
        </a>
      </div>
    </div>
  </div>

  <!-- Main Content -->
  <div class="row g-4 mb-4">
    <!-- Health Score Card -->
    <div class="col-lg-4">
      <div class="glass-card p-4 text-center h-100">
        <div class="health-icon icon-wrapper mx-auto">
          <i class="fas fa-heartbeat"></i>
        </div>
        <h5 class="text-white mb-3">Machine Health Score</h5>
        <div style="position: relative; width: 140px; height: 140px; margin: 0 auto;">
          <canvas id="healthChart" width="140" height="140"></canvas>
        </div>
        <div class="mt-3">
          <div class="row text-center">
            <div class="col-4">
              <div class="small text-white-50">Temperature</div>
              <div class="h5 text-white mb-0"><span id="temp">{{ temp }}</span>°C</div>
            </div>
            <div class="col-4">
              <div class="small text-white-50">Power</div>
              <div class="h5 text-white mb-0"><span id="power">{{ power }}</span>W</div>
            </div>
            <div class="col-4">
              <div class="small text-white-50">Status</div>
              <div id="status" class="mt-1">
                {% if downtime == 1 %}
                  <span class="status-badge status-downtime pulse">
                    <i class="fas fa-exclamation-circle me-1"></i>Down
                  </span>
                {% else %}
                  <span class="status-badge status-running">
                    <i class="fas fa-check-circle me-1"></i>Running
                  </span>
                {% endif %}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Live Trends Chart -->
    <div class="col-lg-8">
      <div class="glass-card p-4 h-100">
        <div class="d-flex justify-content-between align-items-center mb-3">
          <div>
            <h5 class="text-white mb-1">Real-Time Performance</h5>
            <p class="text-white-50 mb-0 small">Live temperature and power consumption trends</p>
          </div>
          <div class="pulse">
            <span class="badge bg-success">
              <i class="fas fa-circle me-1"></i>Live
            </span>
          </div>
        </div>
        <div class="chart-container">
          <canvas id="mainChart" style="max-height: 300px;"></canvas>
        </div>
      </div>
    </div>
  </div>

  <!-- Secondary Row -->
  <div class="row g-4 mb-4">
    <!-- Alerts Panel -->
    <div class="col-lg-6">
      <div class="glass-card p-4 h-100">
        <div class="d-flex align-items-center mb-3">
          <div class="temp-icon icon-wrapper me-3">
            <i class="fas fa-bell"></i>
          </div>
          <div>
            <h5 class="text-white mb-0">Active Alerts</h5>
            <p class="text-white-50 mb-0 small">Real-time system notifications</p>
          </div>
        </div>
        <div id="alertsList">
          <!-- Alerts populated by JavaScript -->
        </div>
      </div>
    </div>

    <!-- Analytics -->
    <div class="col-lg-6">
      <div class="glass-card p-4 h-100">
        <div class="d-flex align-items-center mb-3">
          <div class="power-icon icon-wrapper me-3">
            <i class="fas fa-chart-line"></i>
          </div>
          <div>
            <h5 class="text-white mb-0">Performance Analytics</h5>
            <p class="text-white-50 mb-0 small">Current session averages</p>
          </div>
        </div>
        <div class="row g-3">
          <div class="col-6">
            <div class="text-center p-3 rounded-3" style="background: rgba(255,255,255,0.1);">
              <div class="small text-white-50">Average Temperature</div>
              <div class="metric-value" id="avgTemp">-</div>
            </div>
          </div>
          <div class="col-6">
            <div class="text-center p-3 rounded-3" style="background: rgba(255,255,255,0.1);">
              <div class="small text-white-50">Average Power</div>
              <div class="metric-value" id="avgPower">-</div>
            </div>
          </div>
          <div class="col-6">
            <div class="text-center p-3 rounded-3" style="background: rgba(255,255,255,0.1);">
              <div class="small text-white-50">Efficiency</div>
              <div class="metric-value text-white">94.2%</div>
            </div>
          </div>
          <div class="col-6">
            <div class="text-center p-3 rounded-3" style="background: rgba(255,255,255,0.1);">
              <div class="small text-white-50">Uptime</div>
              <div class="metric-value text-white">23.5h</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <!-- Footer -->
  <div class="text-center mt-4">
    <p class="text-white-50">
      <i class="fas fa-cog me-2"></i>
      Prototype — Low Cost Digital Twin Development for Small &amp; Medium Enterprises
    </p>
  </div>
</div>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns"></script>
<script>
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

// Chart variables
let mainChart, healthChart;

// Main chart function
function createMainChart(ctx, labels, tempData, powerData) {
  return new Chart(ctx, {
    type: 'line',
    data: { 
      labels: labels,
      datasets: [
        { 
          label: 'Temperature (°C)', 
          data: tempData, 
          yAxisID: 'y1',
          borderColor: '#ff6b6b',
          backgroundColor: 'rgba(255, 107, 107, 0.1)',
          borderWidth: 3,
          fill: true,
          tension: 0.4,
          pointRadius: 2,
          pointHoverRadius: 6
        },
        { 
          label: 'Power (W)', 
          data: powerData, 
          yAxisID: 'y2',
          borderColor: '#667eea',
          backgroundColor: 'rgba(102, 126, 234, 0.1)',
          borderWidth: 3,
          fill: true,
          tension: 0.4,
          pointRadius: 2,
          pointHoverRadius: 6
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: {
          display: true,
          position: 'top',
          labels: { padding: 20, usePointStyle: true }
        }
      },
      scales: {
        x: { 
          type: 'time', 
          time: { unit: 'minute', displayFormats: { minute: 'HH:mm' } },
          grid: { display: false }
        },
        y1: { 
          type: 'linear', 
          position: 'left',
          title: { display: true, text: 'Temperature (°C)' },
          grid: { color: 'rgba(255, 107, 107, 0.1)' }
        },
        y2: { 
          type: 'linear', 
          position: 'right',
          title: { display: true, text: 'Power (W)' },
          grid: { drawOnChartArea: false }
        }
      }
    }
  });
}

// Health chart function
function createHealthChart(ctx, health) {
  const healthColor = health > 70 ? '#38ef7d' : (health > 40 ? '#feca57' : '#ff6b6b');
  
  return new Chart(ctx, {
    type: 'doughnut',
    data: {
      datasets: [{
        data: [health, 100-health],
        backgroundColor: [healthColor, 'rgba(255, 255, 255, 0.1)'],
        borderWidth: 0,
        cutout: '80%'
      }]
    },
    options: {
      responsive: false,
      plugins: { 
        legend: { display: false }, 
        tooltip: { enabled: false } 
      }
    },
    plugins: [{
      id: 'centerText',
      beforeDraw: function(chart) {
        const ctx = chart.ctx;
        const centerX = chart.chartArea.left + (chart.chartArea.right - chart.chartArea.left) / 2;
        const centerY = chart.chartArea.top + (chart.chartArea.bottom - chart.chartArea.top) / 2;
        
        ctx.save();
        ctx.font = "bold 24px sans-serif";
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(health + "%", centerX, centerY - 5);
        
        ctx.font = "600 10px sans-serif";
        ctx.fillStyle = "rgba(255, 255, 255, 0.8)";
        ctx.fillText("HEALTH", centerX, centerY + 15);
        ctx.restore();
      }
    }]
  });
}

// Initialize charts and start updates
async function init() {
  try {
    const history = await fetchHistory();
    if (!history) return;
    
    const labels = history.timestamps.map(t => new Date(t));
    
    // Create main chart
    const mainCtx = document.getElementById('mainChart').getContext('2d');
    mainChart = createMainChart(mainCtx, labels, history.temperature, history.power);
    
    // Create health chart
    const healthCtx = document.getElementById('healthChart').getContext('2d');
    healthChart = createHealthChart(healthCtx, {{ health }});
    
    // Start live updates
    updateLive();
    setInterval(updateLive, 5000);
  } catch (error) {
    console.error('Error initializing charts:', error);
  }
}

// Update live data
async function updateLive() {
  try {
    const data = await fetchData();
    if (!data) return;
    
    // Update display values
    document.getElementById('temp').textContent = data.temperature;
    document.getElementById('power').textContent = data.power;
    
    // Update status
    const statusElement = document.getElementById('status');
    if (data.downtime == 1) {
      statusElement.innerHTML = '<span class="status-badge status-downtime pulse"><i class="fas fa-exclamation-circle me-1"></i>Down</span>';
    } else {
      statusElement.innerHTML = '<span class="status-badge status-running"><i class="fas fa-check-circle me-1"></i>Running</span>';
    }

    // Update health chart
    if (healthChart) {
      const healthColor = data.health > 70 ? '#38ef7d' : (data.health > 40 ? '#feca57' : '#ff6b6b');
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
      
      // Keep only last 60 points
      if (mainChart.data.labels.length > 60) { 
        mainChart.data.labels.shift(); 
        mainChart.data.datasets[0].data.shift(); 
        mainChart.data.datasets[1].data.shift(); 
      }
      mainChart.update('none');
    }

    // Update alerts
    updateAlerts(data);
    
    // Update averages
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
    alerts.push({
      time: now,
      msg: 'Critical: Overheating risk detected',
      icon: 'fas fa-temperature-high',
      severity: 'danger'
    });
  }
  if (data.power > 1450) {
    alerts.push({
      time: now,
      msg: 'Warning: High power spike detected',
      icon: 'fas fa-bolt',
      severity: 'warning'
    });
  }
  if (data.downtime == 1) {
    alerts.push({
      time: now,
      msg: 'Alert: Machine is offline',
      icon: 'fas fa-power-off',
      severity: 'danger'
    });
  }
  
  const alertsList = document.getElementById('alertsList');
  alertsList.innerHTML = '';
  
  if (alerts.length === 0) {
    alertsList.innerHTML = '<div class="alert-item text-center"><i class="fas fa-check-circle text-success me-2"></i>All systems operating normally</div>';
  } else {
    alerts.forEach(alert => {
      const alertDiv = document.createElement('div');
      alertDiv.className = 'alert-item';
      alertDiv.innerHTML = `
        <div class="d-flex align-items-center">
          <i class="${alert.icon} me-3 text-${alert.severity}"></i>
          <div class="flex-grow-1">
            <div class="fw-bold">${alert.msg}</div>
            <small class="text-muted">${alert.time}</small>
          </div>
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
    
    const avgTemp = Math.round(tempData.reduce((sum, val) => sum + val, 0) / tempData.length);
    const avgPower = Math.round(powerData.reduce((sum, val) => sum + val, 0) / powerData.length);
    
    document.getElementById('avgTemp').textContent = avgTemp + '°C';
    document.getElementById('avgPower').textContent = avgPower + 'W';
  }
}

// Start the application when page loads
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
    alerts_list = [
        {"time": "10:05", "msg": "Overheating risk on Machine A", "severity": "high", "icon": "fas fa-temperature-high"},
        {"time": "11:20", "msg": "High power spike detected", "severity": "medium", "icon": "fas fa-bolt"},
        {"time": "12:45", "msg": "Maintenance reminder", "severity": "low", "icon": "fas fa-tools"},
        {"time": "13:30", "msg": "Performance optimization completed", "severity": "info", "icon": "fas fa-check-circle"},
    ]
    return render_template_string("""
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Alerts | Digital Twin Portal</title>
      <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
      <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
      <style>
        body { 
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
          min-height: 100vh;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .glass-card {
          background: rgba(255, 255, 255, 0.15);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border: 1px solid rgba(255, 255, 255, 0.2);
          border-radius: 20px;
          box-shadow: 0 8px 32px rgba(31, 38, 135, 0.37);
        }
        .alert-item {
          background: rgba(255, 255, 255, 0.9);
          border-radius: 15px;
          padding: 20px;
          margin-bottom: 15px;
          transition: all 0.3s ease;
          border-left: 5px solid;
        }
        .alert-high { border-left-color: #ff6b6b; }
        .alert-medium { border-left-color: #feca57; }
        .alert-low { border-left-color: #48dbfb; }
        .alert-info { border-left-color: #0abde3; }
        .alert-item:hover { 
          transform: translateY(-3px); 
          box-shadow: 0 10px 30px rgba(0,0,0,0.15); 
        }
        .gradient-text { 
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
          -webkit-background-clip: text; 
          -webkit-text-fill-color: transparent; 
          background-clip: text;
        }
      </style>
    </head>
    <body>
    <div class="container py-4">
      <div class="glass-card p-4 mb-4">
        <div class="row align-items-center">
          <div class="col-md-8">
            <h1 class="h3 gradient-text mb-1 fw-bold">System Alerts</h1>
            <p class="text-white-50 mb-0">Real-time monitoring and notifications</p>
          </div>
          <div class="col-md-4 text-end">
            <a href="/" class="btn btn-outline-light btn-sm">
              <i class="fas fa-arrow-left me-2"></i>Back to Dashboard
            </a>
          </div>
        </div>
      </div>
      
      <div class="glass-card p-4">
        {% for a in alerts %}
          <div class="alert-item alert-{{ a.severity }}">
            <div class="d-flex align-items-center">
              <div class="me-3">
                <i class="{{ a.icon }} fa-2x {% if a.severity == 'high' %}text-danger{% elif a.severity == 'medium' %}text-warning{% elif a.severity == 'low' %}text-info{% else %}text-success{% endif %}"></i>
              </div>
              <div class="flex-grow-1">
                <h5 class="mb-1">{{ a.msg }}</h5>
                <small class="text-muted">
                  <i class="fas fa-clock me-1"></i>{{ a.time }} - 
                  <span class="badge {% if a.severity == 'high' %}bg-danger{% elif a.severity == 'medium' %}bg-warning text-dark{% elif a.severity == 'low' %}bg-info{% else %}bg-success{% endif %}">
                    {{ a.severity|title }} Priority
                  </span>
                </small>
              </div>
            </div>
          </div>
        {% endfor %}
      </div>
    </div>
    </body>
    </html>
    """, alerts=alerts_list)

# -----------------------------
# Enhanced Reports Page
# -----------------------------
@app.route("/reports")
def reports_page():
    report = {"energy_used": 120, "energy_wasted": 15, "downtime_hours": 2, "efficiency": 85}
    return render_template_string("""
    <!doctype html>
    <html>
    <head>
      <meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <title>Reports | Digital Twin Portal</title>
      <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
      <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css" rel="stylesheet">
      <style>
        body { 
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
          min-height: 100vh;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .glass-card {
          background: rgba(255, 255, 255, 0.15);
          backdrop-filter: blur(20px);
          -webkit-backdrop-filter: blur(20px);
          border: 1px solid rgba(255, 255, 255, 0.2);
          border-radius: 20px;
          box-shadow: 0 8px 32px rgba(31, 38, 135, 0.37);
        }
        .metric-card {
          background: rgba(255, 255, 255, 0.9);
          border-radius: 15px;
          padding: 25px;
          text-align: center;
          transition: all 0.3s ease;
        }
        .metric-card:hover { 
          transform: translateY(-5px); 
          box-shadow: 0 15px 40px rgba(0,0,0,0.1); 
        }
        .metric-value {
          font-size: 2.5rem;
          font-weight: 800;
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
          -webkit-background-clip: text;
          -webkit-text-fill-color: transparent;
          background-clip: text;
        }
        .gradient-text { 
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); 
          -webkit-background-clip: text; 
          -webkit-text-fill-color: transparent; 
          background-clip: text;
        }
        .icon-wrapper {
          width: 60px;
          height: 60px;
          border-radius: 15px;
          display: flex;
          align-items: center;
          justify-content: center;
          font-size: 1.5rem;
          color: white;
          margin: 0 auto 15px;
        }
        .energy-icon { background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%); }
        .waste-icon { background: linear-gradient(135deg, #ff6b6b 0%, #ee5a52 100%); }
        .time-icon { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); }
      </style>
    </head>
    <body>
    <div class="container py-4">
      <div class="glass-card p-4 mb-4">
        <div class="row align-items-center">
          <div class="col-md-8">
            <h1 class="h3 gradient-text mb-1 fw-bold">Performance Report</h1>
            <p class="text-white-50 mb-0">Daily operational insights and analytics</p>
          </div>
          <div class="col-md-4 text-end">
            <a href="/" class="btn btn-outline-light btn-sm">
              <i class="fas fa-arrow-left me-2"></i>Back to Dashboard
            </a>
          </div>
        </div>
      </div>
      
      <div class="row g-4 mb-4">
        <div class="col-lg-3 col-md-6">
          <div class="metric-card">
            <div class="energy-icon icon-wrapper">
              <i class="fas fa-bolt"></i>
            </div>
            <div class="metric-value">{{ r.energy_used }}</div>
            <div class="h6 text-muted mb-0">kWh Used</div>
            <small class="text-success">
              <i class="fas fa-arrow-up"></i> 5% from yesterday
            </small>
          </div>
        </div>
        <div class="col-lg-3 col-md-6">
          <div class="metric-card">
            <div class="waste-icon icon-wrapper">
              <i class="fas fa-exclamation-triangle"></i>
            </div>
            <div class="metric-value">{{ r.energy_wasted }}</div>
            <div class="h6 text-muted mb-0">kWh Wasted</div>
            <small class="text-danger">
              <i class="fas fa-arrow-up"></i> 12% from yesterday
            </small>
          </div>
        </div>
        <div class="col-lg-3 col-md-6">
          <div class="metric-card">
            <div class="time-icon icon-wrapper">
              <i class="fas fa-clock"></i>
            </div>
            <div class="metric-value">{{ r.downtime_hours }}</div>
            <div class="h6 text-muted mb-0">Hours Downtime</div>
            <small class="text-warning">
              <i class="fas fa-minus"></i> Same as yesterday
            </small>
          </div>
        </div>
        <div class="col-lg-3 col-md-6">
          <div class="metric-card">
            <div class="efficiency-icon icon-wrapper">
              <i class="fas fa-tachometer-alt"></i>
            </div>
            <div class="metric-value">{{ r.efficiency }}%</div>
            <div class="h6 text-muted mb-0">Efficiency</div>
            <small class="text-success">
              <i class="fas fa-arrow-up"></i> 3% from yesterday
            </small>
          </div>
        </div>
      </div>

      <div class="row g-4">
        <div class="col-lg-6">
          <div class="glass-card p-4">
            <h5 class="text-white mb-3">
              <i class="fas fa-chart-pie me-2"></i>Energy Distribution
            </h5>
            <div style="background: rgba(255,255,255,0.9); border-radius: 10px; padding: 20px;">
              <canvas id="energyChart" height="200"></canvas>
            </div>
          </div>
        </div>
        <div class="col-lg-6">
          <div class="glass-card p-4">
            <h5 class="text-white mb-3">
              <i class="fas fa-list-alt me-2"></i>Recommendations
            </h5>
            <div class="list-group list-group-flush">
              <div class="list-group-item bg-transparent border-0 text-white">
                <i class="fas fa-lightbulb text-warning me-2"></i>
                Reduce peak hour operations to save 15% energy cost
              </div>
              <div class="list-group-item bg-transparent border-0 text-white">
                <i class="fas fa-wrench text-info me-2"></i>
                Schedule preventive maintenance to reduce downtime
              </div>
              <div class="list-group-item bg-transparent border-0 text-white">
                <i class="fas fa-thermometer-half text-danger me-2"></i>
                Install better cooling system for temperature control
              </div>
              <div class="list-group-item bg-transparent border-0 text-white">
                <i class="fas fa-chart-line text-success me-2"></i>
                Current efficiency is above industry average
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script>
      // Energy distribution chart
      const ctx = document.getElementById('energyChart').getContext('2d');
      new Chart(ctx, {
        type: 'doughnut',
        data: {
          labels: ['Productive Energy', 'Wasted Energy', 'Idle Energy'],
          datasets: [{
            data: [{{ r.energy_used - r.energy_wasted }}, {{ r.energy_wasted }}, 25],
            backgroundColor: [
              '#38ef7d',
              '#ff6b6b',
              '#feca57'
            ],
            borderWidth: 0
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: {
              position: 'bottom',
              labels: {
                padding: 20,
                usePointStyle: true
              }
            }
          }
        }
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
    app.run(host="0.0.0.0", port=port, debug=True, use_reloader=False, threaded=True)