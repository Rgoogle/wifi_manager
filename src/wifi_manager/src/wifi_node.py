#! /usr/bin/env python3

import rospy
import actionlib
import threading
import sys
import os
from gi.repository import GLib

from wifi_manager.network_adapter import NetworkAdapter

from wifi_manager.msg import (
    WifiNetwork, 
    ScanWifiAction, ScanWifiResult, ScanWifiFeedback, 
    ConnectWifiAction, ConnectWifiResult, ConnectWifiFeedback,
    SetWifiStateAction, SetWifiStateResult, SetWifiStateFeedback,
    SetHotspotStateAction, SetHotspotStateResult, SetHotspotStateFeedback
)

class WifiManagerNode:
    def __init__(self):
        rospy.init_node('wifi_manager_node')
        
        self.adapter = NetworkAdapter()
        self.lock = threading.RLock()
        
        # Track the strictly single "current active action" for preemption
        self.current_action_server = None
        self.current_action_name = ""
        
        # Concurrency control
        self.last_command_id = 0
        self.command_lock = threading.Lock()
        
        # Action Servers
        self.scan_as = actionlib.SimpleActionServer(
            'wifi_scan', 
            ScanWifiAction, 
            execute_cb=self.scan_cb, 
            auto_start=False
        )
        self.connect_as = actionlib.SimpleActionServer(
            'wifi_connect', 
            ConnectWifiAction, 
            execute_cb=self.connect_cb, 
            auto_start=False
        )
        self.wifi_state_as = actionlib.SimpleActionServer(
            'set_wifi_state', 
            SetWifiStateAction, 
            execute_cb=self.set_wifi_action_cb, 
            auto_start=False
        )
        self.hotspot_state_as = actionlib.SimpleActionServer(
            'set_hotspot_state', 
            SetHotspotStateAction, 
            execute_cb=self.set_hotspot_action_cb, 
            auto_start=False
        )
        
        self.scan_as.start()
        self.connect_as.start()
        self.wifi_state_as.start()
        self.hotspot_state_as.start()
        
        rospy.loginfo("Wifi Manager Node Started (All Actions)")

    def _get_command_token(self):
        """
        Generates a new command ID.
        Returns (token_id, check_function)
        check_function() returns True if this token is still the latest.
        """
        with self.command_lock:
            self.last_command_id += 1
            token = self.last_command_id
            
        def check():
            with self.command_lock:
                is_latest = (self.last_command_id == token)
            return is_latest
            
        return token, check

    def _preempt_current(self, new_action_name):
        """
        Preempts the currently running action if it exists.
        """
        if self.current_action_server:
            if self.current_action_server.is_active():
                rospy.logwarn(f"Preempting {self.current_action_name} for {new_action_name}")
                self.current_action_server.set_preempted()
            self.current_action_server = None
            self.current_action_name = ""

    def scan_cb(self, goal):
        token, is_still_active = self._get_command_token()
        
        with self.lock:
            self._preempt_current("Scan")
            self.current_action_server = self.scan_as
            self.current_action_name = "Scan"
            
        feedback = ScanWifiFeedback()
        result = ScanWifiResult()
        result.networks = []
        
        # Define callback for adapter to push results directly
        def on_network_found(ssid, bssid, signal, security):
            if not is_still_active() or self.scan_as.is_preempt_requested():
                return
            
            # Publish feedback
            net = WifiNetwork()
            net.ssid = ssid
            net.bssid = bssid
            net.signal_level = signal
            net.security = security
            feedback.found_network = net
            self.scan_as.publish_feedback(feedback)
            
            # Add to result
            result.networks.append(net)
        
        # Start scan logic
        if not is_still_active():
            self.scan_as.set_aborted(text="Preempted by newer command")
            return

        success = self.adapter.request_scan(on_network_found, check_cancel=is_still_active, timeout=5.0)
        if not success:
            if self.scan_as.is_active():
                 self.scan_as.set_aborted()
            return
            
        # Wait loop (simulated duration for gathering results)
        rate = rospy.Rate(10)
        start_time = rospy.Time.now()
        scan_duration = rospy.Duration(5.0) 
        
        while (rospy.Time.now() - start_time) < scan_duration:
            if not is_still_active():
                 rospy.logwarn("Scan stopped: Newer command received")
                 if self.scan_as.is_active():
                    self.scan_as.set_aborted(text="Preempted by newer command")
                 return
            if self.scan_as.is_preempt_requested():
                rospy.loginfo("Scan preempted")
                self.scan_as.set_preempted()
                return
            rate.sleep()
            
        # Final check
        if not is_still_active():
             if self.scan_as.is_active():
                self.scan_as.set_aborted()
             return

        # Final collection
        full_list = self.adapter.get_scan_results()
        result.networks = []
        for item in full_list:
            net = WifiNetwork()
            net.ssid = item['ssid']
            net.bssid = item['bssid']
            net.signal_level = item['signal_level']
            net.security = item['security']
            result.networks.append(net)
            
        self.scan_as.set_succeeded(result)
        with self.lock:
            if self.current_action_server == self.scan_as:
                self.current_action_server = None

    def connect_cb(self, goal):
        token, is_still_active = self._get_command_token()
        
        with self.lock:
            self._preempt_current("Connect")
            self.current_action_server = self.connect_as
            self.current_action_name = "Connect"
            
        feedback = ConnectWifiFeedback()
        result = ConnectWifiResult()
        
        if not is_still_active():
            result.success = False
            result.message = "Preempted by newer command"
            self.connect_as.set_aborted(result)
            return
            
        feedback.status = "Initiating Connection..."
        self.connect_as.publish_feedback(feedback)
        
        # Connect
        success, msg, active_con_path = self.adapter.connect(goal.ssid, goal.password, check_cancel=is_still_active)
        if not success:
            result.success = False
            result.message = msg
            if self.connect_as.is_active():
                 self.connect_as.set_aborted(result)
            return

        # Monitor Connection State using Event-Driven Wait
        wait_success, wait_msg = self.adapter.wait_for_connection(
            active_con_path, 
            timeout=30.0, 
            check_cancel=is_still_active
        )
        
        if not is_still_active():
            result.success = False
            result.message = "Aborted: Newer command received"
            if self.connect_as.is_active():
                self.connect_as.set_aborted(result)
            return

        if self.connect_as.is_preempt_requested():
             self.connect_as.set_preempted()
             return

        result.success = wait_success
        result.message = wait_msg
        
        # Special case: If connection object disappeared, verify we're not actually connected
        # (NetworkManager sometimes replaces our connection with an existing profile)
        if not wait_success and "disappeared" in wait_msg.lower():
            rospy.loginfo(f"Verifying connection status for '{goal.ssid}' after object disappeared...")
            verify_path = self.adapter._get_active_connection_path_by_ssid(goal.ssid)
            if verify_path:
                verify_state = self.adapter.check_connection_state(verify_path)
                if verify_state == 2:  # Activated
                    rospy.loginfo(f"Actually connected to '{goal.ssid}' despite object disappearance!")
                    result.success = True
                    result.message = "Connection successful (verified)"
        
        if wait_success or result.success:
            self.connect_as.set_succeeded(result)
        else:
            self.connect_as.set_aborted(result)
        
        with self.lock:
            if self.current_action_server == self.connect_as:
                self.current_action_server = None

    def set_wifi_action_cb(self, goal):
        token, is_still_active = self._get_command_token()
        
        with self.lock:
            self._preempt_current("SetWifi")
            self.current_action_server = self.wifi_state_as
            self.current_action_name = "SetWifi"
        
        rospy.loginfo(f"Setting Wifi Enabled: {goal.enable}")
        result = SetWifiStateResult()
        
        if not is_still_active():
            result.success = False
            result.message = "Preempted by newer command"
            self.wifi_state_as.set_aborted(result)
            return
            
        success, msg = self.adapter.set_wifi_enabled(goal.enable, check_cancel=is_still_active)
        result.success = success
        result.message = msg
        
        if success:
             self.wifi_state_as.set_succeeded(result)
        else:
             self.wifi_state_as.set_aborted(result)
             
        with self.lock:
            if self.current_action_server == self.wifi_state_as:
                self.current_action_server = None

    def set_hotspot_action_cb(self, goal):
        token, is_still_active = self._get_command_token()
        
        with self.lock:
            self._preempt_current("SetHotspot")
            self.current_action_server = self.hotspot_state_as
            self.current_action_name = "SetHotspot"
            
        rospy.loginfo(f"Setting Hotspot Enabled: {goal.enable}")
        result = SetHotspotStateResult()
        
        if not is_still_active():
             result.success = False
             result.message = "Preempted by newer command"
             self.hotspot_state_as.set_aborted(result)
             return

        success = False
        msg = ""
        if goal.enable:
            success, msg = self.adapter.start_hotspot(goal.ssid, goal.password, check_cancel=is_still_active)
        else:
            success, msg = self.adapter.stop_hotspot() # Stop logic is usually fast, but ideally pass cancel check
            
        result.success = success
        result.message = msg
        
        if success:
             self.hotspot_state_as.set_succeeded(result)
        else:
             self.hotspot_state_as.set_aborted(result)
             
        with self.lock:
            if self.current_action_server == self.hotspot_state_as:
                self.current_action_server = None

if __name__ == '__main__':
    try:
        node = WifiManagerNode()
        
        # We need to run GLib MainLoop for DBus signals
        loop = GLib.MainLoop()
        
        # Helper to shut down GLib loop when ROS shuts down
        def check_ros_shutdown():
            if rospy.is_shutdown():
                loop.quit()
                return False # Stop timer
            return True # Continue timer

        # Check every 200ms
        GLib.timeout_add(200, check_ros_shutdown)
        
        loop.run()
        
    except rospy.ROSInterruptException:
        pass
    except Exception as e:
        print(f"Node error: {e}")
