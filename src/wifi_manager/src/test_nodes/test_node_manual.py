#!/usr/bin/env python3

import rospy
import actionlib
import sys
from wifi_manager.msg import (
    ScanWifiAction, ScanWifiGoal, 
    ConnectWifiAction, ConnectWifiGoal, 
    WifiNetwork,
    SetWifiStateAction, SetWifiStateGoal,
    SetHotspotStateAction, SetHotspotStateGoal
)

class ManualTester:
    def __init__(self):
        rospy.init_node('test_node_manual', anonymous=True)
        # We don't want spin() blocking, we will use input loop

        self.wifi_client = actionlib.SimpleActionClient('set_wifi_state', SetWifiStateAction)
        self.hotspot_client = actionlib.SimpleActionClient('set_hotspot_state', SetHotspotStateAction)
        
    def set_wifi(self, enable):
        print(f"Calling SetWifiStateAction({enable})...")
        if not self.wifi_client.wait_for_server(timeout=rospy.Duration(2.0)):
             print("SetWifi server not available")
             return

        goal = SetWifiStateGoal(enable=enable)
        self.wifi_client.send_goal(goal)
        self.wifi_client.wait_for_result()
        res = self.wifi_client.get_result()
        if res:
            print(f"Result: {res.success}")
            print(f"Message: {res.message}")
        else:
            print("Action Failed/Timeout")

    def scan(self):
        print("Starting Scan Action...")
        client = actionlib.SimpleActionClient('wifi_scan', ScanWifiAction)
        if not client.wait_for_server(timeout=rospy.Duration(5.0)):
            print("Scan Server not found.")
            return
            
        goal = ScanWifiGoal(start=True)
        client.send_goal(goal, feedback_cb=self._scan_feedback)
        client.wait_for_result()
        res = client.get_result()
        if res:
             print(f"\nScan Finished. Found {len(res.networks)} networks.")
             for n in res.networks:
                 print(f" - {n.ssid} ({n.signal_level}%) [{n.security}]")
        else:
             print("Scan failed or returned no result.")

    def _scan_feedback(self, fb):
        if fb.found_network:
             print(f"\n   -> Found: {fb.found_network.ssid}")
        else:
             sys.stdout.write(".")
             sys.stdout.flush()

    def connect(self, ssid, password):
        print(f"Connecting to '{ssid}'...")
        client = actionlib.SimpleActionClient('wifi_connect', ConnectWifiAction)
        if not client.wait_for_server(timeout=rospy.Duration(5.0)):
            print("Connect Server not found.")
            return
            
        goal = ConnectWifiGoal(ssid=ssid, password=password)
        
        def feedback_cb(fb):
            print(f"  [Feedback] Status: {fb.status}")
            
        def active_cb():
            print("  [Action] Goal Active (Connected to Server)")

        # Send goal with callbacks
        client.send_goal(goal, active_cb=active_cb, feedback_cb=feedback_cb)
        
        # Wait for result with timeout
        print("  Waiting for result (Max 30s)...")
        if client.wait_for_result(timeout=rospy.Duration(30.0)):
            res = client.get_result()
            print(f"Connect Result: {res.success}")
            print(f"Message: {res.message}")
        else:
            print("Connect action timed out!")
            client.cancel_goal()

    def set_hotspot(self, enable, ssid="ManualHotspot", pwd="password123"):
        print(f"Calling SetHotspotStateAction({enable}, {ssid})...")
        if not self.hotspot_client.wait_for_server(timeout=rospy.Duration(2.0)):
             print("SetHotspot server not available")
             return

        goal = SetHotspotStateGoal(enable=enable, ssid=ssid, password=pwd)
        self.hotspot_client.send_goal(goal)
        self.hotspot_client.wait_for_result()
        res = self.hotspot_client.get_result()
        if res:
            print(f"Result: {res.success}")
            print(f"Message: {res.message}")
        else:
            print("Action Failed/Timeout")

    def run(self):
        while not rospy.is_shutdown():
            print("\n--- Manual WiFi Control ---")
            print("1: Enable WiFi")
            print("2: Disable WiFi")
            print("3: Scan WiFi")
            print("4: Connect to 'Mi99' (No Password)")
            print("5: Connect to Custom...")
            print("6: Enable Hotspot (Custom)")
            print("7: Disable Hotspot")
            print("q: Quit")
            
            try:
                choice = input("Select option: ")
            except EOFError:
                break
                
            if choice == '1':
                self.set_wifi(True)
            elif choice == '2':
                self.set_wifi(False)
            elif choice == '3':
                self.scan()
            elif choice == '4':
                self.connect("Mi99", "12345678")
            elif choice == '5':
                s = input("Enter SSID: ")
                p = input("Enter Password (leave empty for open): ")
                self.connect(s, p)
            elif choice == '6':
                s = input("Enter Hotspot SSID: ")
                p = input("Enter Password: ")
                self.set_hotspot(True, s, p)
            elif choice == '7':
                self.set_hotspot(False)
            elif choice == 'q':
                break
            else:
                print("Invalid option.")

if __name__ == '__main__':
    tester = ManualTester()
    tester.run()
