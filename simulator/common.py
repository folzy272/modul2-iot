"""MQTT 3.1.1. A separate client and retained presence for each process."""
import json
import os
import signal
from pathlib import Path
from threading import Event
import paho.mqtt.client as mqtt


def publish(client, topic, value, retain=False):
    if isinstance(value, dict):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return client.publish("v4/" + topic, value, qos=1, retain=retain)


def connect(role, topics, handler):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="machine04-" + role,
                         protocol=mqtt.MQTTv311, clean_session=True)
    password = Path(os.getenv("MQTT_PASSWORD_FILE", "/auth/password")).read_text().strip()
    if not password:
        raise ValueError("Missing MQTT password")
    client.username_pw_set("machine", password)
    client.will_set("v4/" + role + "/status", "OFF", qos=1, retain=True)
    stop = Event()

    def connected(c, userdata, flags, reason, properties):
        if reason.is_failure:
            print(role, "MQTT:", reason, flush=True)
            return
        for topic in topics:
            c.subscribe("v4/" + topic, qos=1)
        publish(c, role + "/status", "ON", retain=True)
        print(role, "online", flush=True)

    def receive(c, userdata, message):
        # Do not replay an obsolete command after reconnecting.
        if not message.retain:
            handler(message.topic[3:], message.payload.decode("utf-8", errors="replace"))

    client.on_connect = connected
    client.on_message = receive
    client.reconnect_delay_set(1, 10)
    client.connect_async(os.getenv("MQTT_HOST", "mosquitto"), 1883, keepalive=10)
    client.loop_start()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    return client, stop


def close(client, role):
    if client.is_connected():
        publish(client, role + "/status", "OFF", True).wait_for_publish(timeout=2)
    client.disconnect()
    client.loop_stop()
