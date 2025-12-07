#!/usr/bin/env python3

import rospy
import actionlib
import time
from wifi_manager.msg import (
    ScanWifiAction, ScanWifiGoal, 
    ConnectWifiAction, ConnectWifiGoal,
    SetWifiStateAction, SetWifiStateGoal,
    SetHotspotStateAction, SetHotspotStateGoal
)

class MatrixTester:
    def __init__(self):
        rospy.init_node('test_node_serial', anonymous=True)
        self.scan_client = actionlib.SimpleActionClient('wifi_scan', ScanWifiAction)
        self.connect_client = actionlib.SimpleActionClient('wifi_connect', ConnectWifiAction)
        self.wifi_client = actionlib.SimpleActionClient('set_wifi_state', SetWifiStateAction)
        self.hotspot_client = actionlib.SimpleActionClient('set_hotspot_state', SetHotspotStateAction)
        
        rospy.loginfo("Waiting for Actions...")
        self.scan_client.wait_for_server()
        self.connect_client.wait_for_server()
        self.wifi_client.wait_for_server()
        self.hotspot_client.wait_for_server()
        rospy.loginfo("Ready.")

    def op_wifi_on(self):
        rospy.loginfo("  [OP] WiFi On")
        goal = SetWifiStateGoal(enable=True)
        self.wifi_client.send_goal(goal)
        if self.wifi_client.wait_for_result(rospy.Duration(5.0)):
            res = self.wifi_client.get_result()
            print(f"    Result: {res.success} ({res.message})")
            return res.success
        print("    Result: Timeout")
        return False

    def op_wifi_off(self):
        rospy.loginfo("  [OP] WiFi Off")
        goal = SetWifiStateGoal(enable=False)
        self.wifi_client.send_goal(goal)
        if self.wifi_client.wait_for_result(rospy.Duration(5.0)):
            res = self.wifi_client.get_result()
            print(f"    Result: {res.success} ({res.message})")
            return res.success
        print("    Result: Timeout")
        return False

    def op_scan(self):
        rospy.loginfo("  [OP] Scan")
        self.scan_client.send_goal(ScanWifiGoal(start=True))
        if self.scan_client.wait_for_result(rospy.Duration(15)):
            res = self.scan_client.get_result()
            count = len(res.networks) if res else 0
            
            ssids = [n.ssid for n in res.networks]
            # print(f"    Result: Found {count} networks: {ssids}")
            print(f"    Result: Found {count} networks")
            if count > 0:
                 print(f"      SSIDs: {ssids}")
            
            return (self.scan_client.get_state() == 3)
        print("    Result: Timeout")
        return False

    def op_connect(self):
        rospy.loginfo("  [OP] Connect('Mi99')")
        self.connect_client.send_goal(ConnectWifiGoal(ssid="Mi99", password="1-9"))
        finished = self.connect_client.wait_for_result(rospy.Duration(35))
        if finished:
            res = self.connect_client.get_result()
            print(f"    Result: {res.success} ({res.message})")
            return True 
        print("    Result: Timeout (Action did not return)")
        return False

    def op_hotspot_on(self):
        rospy.loginfo("  [OP] Hotspot On")
        goal = SetHotspotStateGoal(enable=True, ssid="TestHS", password="12345678")
        self.hotspot_client.send_goal(goal)
        if self.hotspot_client.wait_for_result(rospy.Duration(10.0)):
            res = self.hotspot_client.get_result()
            print(f"    Result: {res.success} ({res.message})")
            return res.success
        print("    Result: Timeout")
        return False

    def op_hotspot_off(self):
        rospy.loginfo("  [OP] Hotspot Off")
        goal = SetHotspotStateGoal(enable=False, ssid="", password="")
        self.hotspot_client.send_goal(goal)
        if self.hotspot_client.wait_for_result(rospy.Duration(10.0)):
            res = self.hotspot_client.get_result()
            print(f"    Result: {res.success} ({res.message})")
            return res.success
        print("    Result: Timeout")
        return False

    def reset_state(self):
        # Reset to known neutral: WiFi ON, No Hotspot
        try:
            self.hotspot_client.send_goal(SetHotspotStateGoal(enable=False, ssid="", password=""))
            self.hotspot_client.wait_for_result(rospy.Duration(2.0))
            
            self.wifi_client.send_goal(SetWifiStateGoal(enable=True))
            self.wifi_client.wait_for_result(rospy.Duration(2.0))
            time.sleep(1) # Settling time
        except: pass

    def run_matrix(self):
        ops = [
            ("WiFi_On", self.op_wifi_on),
            ("WiFi_Off", self.op_wifi_off),
            ("Scan", self.op_scan),
            ("Connect", self.op_connect),
            ("Hotspot_On", self.op_hotspot_on),
            ("Hotspot_Off", self.op_hotspot_off),
        ]

        total = len(ops) * len(ops)
        count = 0
        
        rospy.loginfo(f"Starting 6x6 Matrix Test ({total} Transitions)...")

        for name1, func1 in ops:
            for name2, func2 in ops:
                count += 1
                rospy.loginfo(f"\n[{count}/{total}] TEST: {name1} -> {name2}")
                
                # 1. Reset
                self.reset_state()
                
                # 2. Setup (Op 1)
                rospy.loginfo(f"  Step 1: {name1}")
                if not func1():
                    print("\033[91m  [FAIL] Step 1 Failed\033[0m")
                    continue
                
                # 3. Transition (Op 2)
                rospy.loginfo(f"  Step 2: {name2}")
                if func2():
                    print("\033[92m  [PASS]\033[0m")
                else:
                    print("\033[91m  [FAIL]\033[0m")
                
                time.sleep(0.5)

if __name__ == '__main__':
    MatrixTester().run_matrix()
