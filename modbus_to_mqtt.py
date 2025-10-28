#!/usr/bin/env python3
"""
Modbus RTU/TCP to MQTT Bridge for Selec MFM383A Multifunction Meter
Reads power data and publishes to MQTT broker
"""

import time
import json
from pymodbus.client import ModbusTcpClient  # For RS485-to-Ethernet converter
# Alternative: from pymodbus.client import ModbusSerialClient  # For direct RS485
import paho.mqtt.client as mqtt
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================
# CONFIGURATION
# ============================================

# Modbus TCP Configuration (for RS485-to-Ethernet converter)
MODBUS_IP = "192.168.1.50"  # IP address of your RS485-to-Ethernet converter
MODBUS_PORT = 502
SLAVE_ID = 1  # Default Modbus slave address (configurable on meter)

# MQTT Configuration
MQTT_BROKER = "localhost"  # Raspberry Pi IP if running remotely
MQTT_PORT = 1883
MQTT_TOPIC = "sensors/power/meter"
MQTT_CLIENT_ID = "selec_mfm383a_bridge"

# Polling interval (seconds)
POLL_INTERVAL = 5

# ============================================
# SELEC MFM383A MODBUS REGISTER MAP
# ============================================
# Based on datasheet pages 2-3

REGISTERS = {
    # Voltage measurements (Page 3 - Table)
    "voltage_l1": {"address": 30001, "count": 2, "type": "float", "unit": "V"},
    "voltage_l2": {"address": 30003, "count": 2, "type": "float", "unit": "V"},
    "voltage_l3": {"address": 30005, "count": 2, "type": "float", "unit": "V"},
    "voltage_avg": {"address": 30007, "count": 2, "type": "float", "unit": "V"},
    
    # Current measurements
    "current_l1": {"address": 30013, "count": 2, "type": "float", "unit": "A"},
    "current_l2": {"address": 30015, "count": 2, "type": "float", "unit": "A"},
    "current_l3": {"address": 30017, "count": 2, "type": "float", "unit": "A"},
    "current_avg": {"address": 30019, "count": 2, "type": "float", "unit": "A"},
    
    # Power measurements (kW)
    "active_power": {"address": 30053, "count": 2, "type": "float", "unit": "kW"},
    "reactive_power": {"address": 30055, "count": 2, "type": "float", "unit": "kVAR"},
    "apparent_power": {"address": 30057, "count": 2, "type": "float", "unit": "kVA"},
    
    # Energy measurements (kWh)
    "active_energy": {"address": 40001, "count": 2, "type": "float", "unit": "kWh"},
    
    # Frequency
    "frequency": {"address": 30071, "count": 2, "type": "float", "unit": "Hz"},
    
    # Power factor
    "power_factor": {"address": 30059, "count": 2, "type": "float", "unit": ""},
}

# ============================================
# MODBUS CLIENT
# ============================================

def create_modbus_client():
    """Create and connect Modbus TCP client"""
    client = ModbusTcpClient(MODBUS_IP, port=MODBUS_PORT)
    return client

# Alternative for direct RS485 connection:
# def create_modbus_client():
#     from pymodbus.client import ModbusSerialClient
#     client = ModbusSerialClient(
#         method='rtu',
#         port='/dev/ttyUSB0',  # USB-to-RS485 adapter port
#         baudrate=9600,
#         parity='N',
#         stopbits=1,
#         bytesize=8,
#         timeout=3
#     )
#     return client

def read_float_register(client, address, count=2):
    """
    Read floating point value from Modbus registers
    Selec MFM383A uses IEEE 754 format (2 registers = 32-bit float)
    """
    try:
        # Modbus addresses are 0-indexed, but datasheet uses 1-indexed
        # Subtract 1 from the address
        result = client.read_holding_registers(address - 1, count, slave=SLAVE_ID)
        
        if result.isError():
            logger.error(f"Error reading register {address}: {result}")
            return None
        
        # Convert two 16-bit registers to 32-bit float
        # High word first, then low word
        import struct
        high_word = result.registers[0]
        low_word = result.registers[1]
        
        # Combine into 32-bit integer
        combined = (high_word << 16) | low_word
        
        # Convert to float
        value = struct.unpack('!f', struct.pack('!I', combined))[0]
        return value
        
    except Exception as e:
        logger.error(f"Exception reading register {address}: {e}")
        return None

def read_all_parameters(client):
    """Read all configured parameters from the meter"""
    data = {
        "timestamp": int(time.time()),
        "device": "Selec_MFM383A",
        "slave_id": SLAVE_ID
    }
    
    for param_name, config in REGISTERS.items():
        value = read_float_register(client, config["address"], config["count"])
        if value is not None:
            data[param_name] = round(value, 3)
            logger.debug(f"{param_name}: {value:.3f} {config['unit']}")
    
    # Calculate total power in Watts for your dashboard
    if "active_power" in data:
        data["power"] = int(data["active_power"] * 1000)  # Convert kW to W
    
    return data

# ============================================
# MQTT CLIENT
# ============================================

def create_mqtt_client():
    """Create and connect MQTT client"""
    client = mqtt.Client(client_id=MQTT_CLIENT_ID)
    
    def on_connect(client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT broker")
        else:
            logger.error(f"Failed to connect to MQTT broker, return code {rc}")
    
    def on_disconnect(client, userdata, rc):
        logger.warning(f"Disconnected from MQTT broker with code {rc}")
    
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        client.loop_start()
        return client
    except Exception as e:
        logger.error(f"Failed to connect to MQTT broker: {e}")
        return None

# ============================================
# MAIN LOOP
# ============================================

def main():
    """Main program loop"""
    logger.info("Starting Selec MFM383A Modbus-to-MQTT Bridge")
    logger.info(f"Modbus TCP: {MODBUS_IP}:{MODBUS_PORT}, Slave ID: {SLAVE_ID}")
    logger.info(f"MQTT Broker: {MQTT_BROKER}:{MQTT_PORT}")
    
    # Create clients
    modbus_client = create_modbus_client()
    mqtt_client = create_mqtt_client()
    
    if not mqtt_client:
        logger.error("Cannot start without MQTT connection")
        return
    
    # Connect to Modbus device
    if not modbus_client.connect():
        logger.error(f"Failed to connect to Modbus device at {MODBUS_IP}:{MODBUS_PORT}")
        return
    
    logger.info("Connected to Modbus device")
    
    try:
        while True:
            # Read all parameters
            data = read_all_parameters(modbus_client)
            
            if data and len(data) > 3:  # More than just timestamp, device, slave_id
                # Convert to JSON
                payload = json.dumps(data, indent=2)
                
                # Publish to MQTT
                result = mqtt_client.publish(MQTT_TOPIC, payload, qos=1)
                
                if result.rc == mqtt.MQTT_ERR_SUCCESS:
                    logger.info(f"Published data: Power={data.get('power', 'N/A')}W, "
                              f"Voltage={data.get('voltage_avg', 'N/A')}V, "
                              f"Current={data.get('current_avg', 'N/A')}A")
                else:
                    logger.error(f"Failed to publish to MQTT: {result.rc}")
            else:
                logger.warning("No valid data read from meter")
            
            # Wait before next reading
            time.sleep(POLL_INTERVAL)
            
    except KeyboardInterrupt:
        logger.info("Shutting down...")
    except Exception as e:
        logger.error(f"Error in main loop: {e}")
    finally:
        modbus_client.close()
        mqtt_client.loop_stop()
        mqtt_client.disconnect()
        logger.info("Shutdown complete")

if __name__ == "__main__":
    main()