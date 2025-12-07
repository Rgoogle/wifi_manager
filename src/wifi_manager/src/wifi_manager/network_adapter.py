import dbus
import dbus.service
import dbus.mainloop.glib
from gi.repository import GLib
import rospy
import uuid
import time
import threading

# NetworkManager D-Bus constants
NM_BUS_NAME = "org.freedesktop.NetworkManager"
NM_OBJ_PATH = "/org/freedesktop/NetworkManager"
NM_IFACE = "org.freedesktop.NetworkManager"
NM_DEVICE_IFACE = "org.freedesktop.NetworkManager.Device"
NM_WIFI_IFACE = "org.freedesktop.NetworkManager.Device.Wireless"
NM_AP_IFACE = "org.freedesktop.NetworkManager.AccessPoint"
NM_SETTINGS_IFACE = "org.freedesktop.NetworkManager.Settings"
NM_CONNECTION_IFACE = "org.freedesktop.NetworkManager.Settings.Connection"
NM_SETTINGS_OBJ_PATH = "/org/freedesktop/NetworkManager/Settings"
NM_ActiveConnection_IFACE = "org.freedesktop.NetworkManager.Connection.Active"
DBUS_PROPS_IFACE = "org.freedesktop.DBus.Properties"

# Device States
NM_DEVICE_STATE_UNKNOWN = 0
NM_DEVICE_STATE_UNMANAGED = 10
NM_DEVICE_STATE_UNAVAILABLE = 20
NM_DEVICE_STATE_DISCONNECTED = 30
NM_DEVICE_STATE_PREPARE = 40
NM_DEVICE_STATE_CONFIG = 50
NM_DEVICE_STATE_NEED_AUTH = 60
NM_DEVICE_STATE_IP_CONFIG = 70
NM_DEVICE_STATE_IP_CHECK = 80
NM_DEVICE_STATE_SECONDARIES = 90
NM_DEVICE_STATE_ACTIVATED = 100
NM_DEVICE_STATE_DEACTIVATING = 110
NM_DEVICE_STATE_FAILED = 120

class NetworkAdapter:
    def __init__(self):
        # Initialize MainLoop for DBus signals
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
        
        self.bus = dbus.SystemBus()
        self.nm_proxy = self.bus.get_object(NM_BUS_NAME, NM_OBJ_PATH)
        self.nm = dbus.Interface(self.nm_proxy, NM_IFACE)
        self.props = dbus.Interface(self.nm_proxy, DBUS_PROPS_IFACE)
        
        self.wifi_device_path = self._find_wifi_device()
        self.wifi_device = None
        self.wifi_iface = None
        self.wifi_props = None
        
        if self.wifi_device_path:
            self._init_device_proxy()
            
        self.scan_callback = None
        
        # We need to run GLib MainLoop loop in a thread or process for signals to work?
        # Typically rospy.spin() blocks main thread. GLib MainLoop also blocks.
        # But signals in dbus-python with glib integration hook into the glib main context.
        # If we don't iterate the context, signals won't arrive.
        # In wifi_node.py we run loop.run().
        
        self._setup_signals()

    def _init_device_proxy(self):
         self.wifi_device = self.bus.get_object(NM_BUS_NAME, self.wifi_device_path)
         self.wifi_iface = dbus.Interface(self.wifi_device, NM_WIFI_IFACE)
         self.wifi_props = dbus.Interface(self.wifi_device, DBUS_PROPS_IFACE)

    def _find_wifi_device(self):
        try:
            devices = self.nm.GetDevices()
            for d_path in devices:
                dev_proxy = self.bus.get_object(NM_BUS_NAME, d_path)
                dev_props = dbus.Interface(dev_proxy, DBUS_PROPS_IFACE)
                if dev_props.Get("org.freedesktop.NetworkManager.Device", "DeviceType") == 2:
                    return d_path
        except Exception:
            pass
        return None

    def _get_device_state(self):
        if not self.wifi_props:
            return NM_DEVICE_STATE_UNKNOWN
        try:
            return self.wifi_props.Get(NM_DEVICE_IFACE, "State")
        except:
            return NM_DEVICE_STATE_UNKNOWN

    def _wait_for_device_ready(self, timeout=10.0, check_cancel=None):
        """
        Waits until device is at least DISCONNECTED (30).
        UNAVAILABLE (20) means firmware missing or radio off.
        """
        start = time.time()
        while time.time() - start < timeout:
            if check_cancel and not check_cancel():
                rospy.logwarn("Wait for device preempted.")
                return False
            state = self._get_device_state()
            if state >= NM_DEVICE_STATE_DISCONNECTED:
                return True
            time.sleep(0.2)
        return False

    def _setup_signals(self):
        if not self.wifi_device:
            return
        try:
            self.bus.add_signal_receiver(
                self._on_ap_added,
                signal_name="AccessPointAdded",
                dbus_interface=NM_WIFI_IFACE,
                path=self.wifi_device_path
            )
        except Exception as e:
            rospy.logwarn(f"Failed to setup signals: {e}")
    
    def set_wifi_enabled(self, enabled, check_cancel=None):
        try:
            current = self.props.Get(NM_IFACE, "WirelessEnabled")
            if current != enabled:
                self.props.Set(NM_IFACE, "WirelessEnabled", enabled)
                
            # If enabling, wait for device to be ready
            if enabled:
                # UX Policy: Enabling WiFi (Station Mode) implies stopping Hotspot
                if self.is_hotspot_active():
                    rospy.loginfo("Enabling WiFi implies Station Mode. Stopping active Hotspot...")
                    self.stop_hotspot()

                if check_cancel and not check_cancel(): return False, "Preempted"
                
                # Re-check device path if it was missing? 
                if not self.wifi_device:
                    self.wifi_device_path = self._find_wifi_device()
                    if self.wifi_device_path:
                         self._init_device_proxy()
                         
                if not self.wifi_device:
                    return False, "No WiFi Connection detected"
                    
                # Wait
                if not self._wait_for_device_ready(timeout=10.0, check_cancel=check_cancel):
                    if check_cancel and not check_cancel():
                         return False, "Preempted during wait"
                    return False, "Timeout waiting for WiFi device to be ready"
                    
            return True, "Success"
        except Exception as e:
            return False, f"D-Bus Error: {e}"

    def is_hotspot_active(self):
        try:
            active_cons = self.props.Get(NM_IFACE, "ActiveConnections")
            for ac_path in active_cons:
                try:
                    ac_proxy = self.bus.get_object(NM_BUS_NAME, ac_path)
                    ac_props = dbus.Interface(ac_proxy, DBUS_PROPS_IFACE)
                    devices = ac_props.Get(NM_ActiveConnection_IFACE, "Devices")
                    if self.wifi_device_path not in devices: continue
                    
                    con_path = ac_props.Get(NM_ActiveConnection_IFACE, "Connection")
                    con_proxy = self.bus.get_object(NM_BUS_NAME, con_path)
                    con_settings = dbus.Interface(con_proxy, NM_CONNECTION_IFACE).GetSettings()
                    
                    if '802-11-wireless' in con_settings:
                        mode = con_settings['802-11-wireless'].get('mode', 'infrastructure')
                        if mode == 'ap':
                            return True
                except: continue
        except: pass
        return False

    def request_scan(self, callback, check_cancel=None, timeout=15.0):
        # 0. Check if Hotspot is active (Users hate scanning while hotspot is on)
        if self.is_hotspot_active():
            rospy.logwarn("Scan requested but Hotspot is active using the same radio. Ignoring.")
            return False

        # Ensure enabled
        success, msg = self.set_wifi_enabled(True, check_cancel=check_cancel)
        if not success:
            rospy.logerr(f"Scan failed to enable wifi: {msg}")
            return False
            
        if not self.wifi_iface:
            return False
        self.scan_callback = callback
        
        # 1. Emit existing (cached) results immediately
        rospy.loginfo("Emitting cached scan results...")
        try:
            aps = self.wifi_iface.GetAccessPoints()
            for ap_path in aps:
                if check_cancel and not check_cancel(): return False
                self._emit_ap_info(ap_path)
        except Exception as e:
            rospy.logwarn(f"Failed to emit cached items: {e}")

        # 2. Request fresh scan
        # Retry logic for Cold Start (Device waking up)
        start_time = time.time()
        while (time.time() - start_time) < timeout:
            if check_cancel and not check_cancel():
                return False
            try:
                self.wifi_iface.RequestScan({})
                return True
            except Exception as e:
                # If device availability issue, wait and retry
                time.sleep(0.5)
                
        rospy.logwarn(f"Scan request timed out after {timeout}s retrying")
        return False
            
    def _emit_ap_info(self, ap_path):
        if not self.scan_callback: return
        try:
            ap_proxy = self.bus.get_object(NM_BUS_NAME, ap_path)
            ap_props = dbus.Interface(ap_proxy, DBUS_PROPS_IFACE)
            ssid_bytes = ap_props.Get(NM_AP_IFACE, "Ssid")
            ssid = bytearray(ssid_bytes).decode('utf-8', errors='ignore')
            strength = ap_props.Get(NM_AP_IFACE, "Strength")
            wpa_flags = ap_props.Get(NM_AP_IFACE, "WpaFlags")
            rsn_flags = ap_props.Get(NM_AP_IFACE, "RsnFlags")
            security = "Encrypted" if (wpa_flags or rsn_flags) else "Open"
            
            self.scan_callback(ssid, str(ap_path), int(strength), security)
        except Exception:
            pass

    def _on_ap_added(self, ap_path):
        self._emit_ap_info(ap_path)

    def get_scan_results(self):
        if not self.wifi_iface:
            return []
        results = []
        try:
            aps = self.wifi_iface.GetAccessPoints()
            for ap_path in aps:
                try:
                    ap_proxy = self.bus.get_object(NM_BUS_NAME, ap_path)
                    ap_props = dbus.Interface(ap_proxy, DBUS_PROPS_IFACE)
                    ssid_bytes = ap_props.Get(NM_AP_IFACE, "Ssid")
                    ssid = bytearray(ssid_bytes).decode('utf-8', errors='ignore')
                    strength = ap_props.Get(NM_AP_IFACE, "Strength")
                    wpa_flags = ap_props.Get(NM_AP_IFACE, "WpaFlags")
                    rsn_flags = ap_props.Get(NM_AP_IFACE, "RsnFlags")
                    security = "Encrypted" if (wpa_flags or rsn_flags) else "Open"
                    results.append({
                        "ssid": ssid,
                        "bssid": str(ap_path), 
                        "signal_level": int(strength),
                        "security": security
                    })
                except:
                    continue
        except Exception:
            pass
        return results

    def _get_active_connection_path_by_ssid(self, ssid):
        try:
            active_cons = self.props.Get(NM_IFACE, "ActiveConnections")
            rospy.loginfo(f"Checking {len(active_cons)} active connections for SSID '{ssid}'...")
            rospy.loginfo(f"Looking for WiFi device: {self.wifi_device_path}")
            
            for ac_path in active_cons:
                try:
                    ac_proxy = self.bus.get_object(NM_BUS_NAME, ac_path)
                    ac_props = dbus.Interface(ac_proxy, DBUS_PROPS_IFACE)
                    
                    # Check connection state
                    state = ac_props.Get(NM_ActiveConnection_IFACE, "State")
                    # Allow Activated (2) OR Activating (1)
                    if state != 2 and state != 1: 
                        rospy.loginfo(f"  Skipping {ac_path}: State is {state} (Need 1 or 2)")
                        continue

                    # Check device
                    devices = ac_props.Get(NM_ActiveConnection_IFACE, "Devices")
                    rospy.loginfo(f"  Connection {ac_path} uses devices: {devices}")
                    
                    if self.wifi_device_path not in devices: 
                        rospy.loginfo(f"  Skipping {ac_path}: Device mismatch (Not {self.wifi_device_path})")
                        continue
                    
                    # Check SSID
                    con_path = ac_props.Get(NM_ActiveConnection_IFACE, "Connection")
                    con_proxy = self.bus.get_object(NM_BUS_NAME, con_path)
                    con_settings = dbus.Interface(con_proxy, NM_CONNECTION_IFACE).GetSettings()
                    
                    if '802-11-wireless' in con_settings:
                        s_wifi = con_settings['802-11-wireless']
                        if 'ssid' in s_wifi:
                             current_ssid_bytes = s_wifi['ssid']
                             current_ssid = bytearray(current_ssid_bytes).decode('utf-8', errors='ignore').strip('\x00')
                             
                             if current_ssid == ssid:
                                 rospy.loginfo(f"Found existing active connection to '{ssid}' at {ac_path} (State: {state})")
                                 return ac_path
                             else:
                                 rospy.loginfo(f"  Skipping {ac_path}: SSID mismatch ('{current_ssid}' vs '{ssid}')")
                        else:
                             rospy.loginfo(f"  Skipping {ac_path}: No SSID in settings")
                    else:
                        rospy.loginfo(f"  Skipping {ac_path}: Not a wireless connection")

                except Exception as e:
                    rospy.logwarn(f"Error checking active connection {ac_path}: {e}")
                    continue
        except Exception as e:
             rospy.logwarn(f"Failed to list active connections: {e}")
        
        rospy.loginfo(f"No active connection found matching '{ssid}'.")
        return None

    def connect(self, ssid, password, check_cancel=None):
        # 1. Ensure enabled
        success, msg = self.set_wifi_enabled(True, check_cancel=check_cancel)
        if not success:
             return False, f"Failed to enable WiFi: {msg}", None

        # OPTIMIZATION: Check if already connected (or connecting) to this SSID
        active_con_path = self._get_active_connection_path_by_ssid(ssid)
        if active_con_path:
             state = self.check_connection_state(active_con_path)
             if state == 2: # Activated
                 rospy.loginfo(f"Already connected to '{ssid}'. Returning success.")
                 return True, "Already connected", active_con_path
             elif state == 1: # Activating
                 rospy.loginfo(f"Already connecting to '{ssid}'. Joining existing attempt.")
                 return True, "Joining existing connection attempt", active_con_path

        # 2. Cleanup ANY existing profile for this SSID
        self._delete_existing_connections(ssid)
        
        active_con_path = None
        
        try:
            rospy.loginfo(f"Creating new connection profile for '{ssid}'...")
            
            s_con = {
                'id': f"{ssid}",
                'type': '802-11-wireless',
                'uuid': str(uuid.uuid4())
            }
            s_wifi = {
                'ssid': dbus.ByteArray(ssid.encode('utf-8')),
                'mode': 'infrastructure'
            }
            
            connection = {
                'connection': s_con,
                '802-11-wireless': s_wifi
            }
            if password:
                s_sec = {
                    'key-mgmt': 'wpa-psk',
                    'psk': password
                }
                connection['802-11-wireless-security'] = s_sec

            # First param is connection dict, second is device, third is specific object (AP) or "/"
            # AddAndActivateConnection returns (connection_path, active_connection_path)
            con_path, active_con_path = self.nm.AddAndActivateConnection(connection, self.wifi_device_path, "/")
            return True, "Connection initiated (new profile)", active_con_path
                
        except Exception as e:
            return False, str(e), None

    def check_connection_state(self, active_con_path):
        """
        Returns state of the active connection:
        1: Activating
        2: Activated
        3: Deactivating
        4: Deactivated (Disconnected/Failed)
        0: Unknown
        """
        try:
            ac_proxy = self.bus.get_object(NM_BUS_NAME, active_con_path)
            ac_props = dbus.Interface(ac_proxy, DBUS_PROPS_IFACE)
            state = ac_props.Get(NM_ActiveConnection_IFACE, "State")
            # State values: 0=Unknown, 1=Activating, 2=Activated, 3=Deactivating, 4=Deactivated
            return state
        except Exception:
            return 0

    def wait_for_connection(self, active_con_path, timeout=30.0, check_cancel=None):
        """
        Waits for the connection to become Activated (2) or Failed (4) using D-Bus signals.
        Returns: (success: bool, message: str)
        """
        # State Reason codes (common ones)
        # 0 = Unknown, 1 = None, 2 = User Disconnected, 3 = Device Disconnected
        # 4 = Service Stopped, 5 = IP Config Invalid, 6 = IP Config Expired
        # 7 = No Secrets (password required), 8 = Supplicant Disconnect (auth failed)
        # 9 = Supplicant Config Failed, 10 = Supplicant Failed, 11 = Supplicant Timeout
        # 12 = PPP Start Failed, etc.
        
        STATE_REASON_MAP = {
            0: "Unknown reason",
            1: "No specific reason",
            2: "User requested disconnect",
            3: "Device disconnected",
            4: "Service stopped",
            5: "IP configuration invalid",
            6: "IP configuration expired",
            7: "No secrets (password required)",
            8: "Authentication failed (wrong password or security settings)",
            9: "Supplicant configuration failed",
            10: "Supplicant failed",
            11: "Supplicant timeout",
            12: "PPP start failed",
            13: "PPP disconnect",
            14: "PPP failed",
            15: "DHCP start failed",
            16: "DHCP error",
            17: "DHCP failed",
            18: "Shared start failed",
            19: "Shared failed",
            20: "AutoIP start failed",
            21: "AutoIP error",
            22: "AutoIP failed",
            23: "ModemManager unavailable",
            24: "SSID not found",
            25: "Secondary connection failed",
        }
        
        # Event to notify state change
        state_changed = threading.Event()
        
        # Callback for PropertiesChanged signal
        def on_properties_changed(interface, changed_props, invalidated_props):
            if interface == NM_ActiveConnection_IFACE:
                if "State" in changed_props or "StateReason" in changed_props:
                    # Notify main loop to check state
                    state_changed.set()

        # Subscribe to signal on this specific path
        try:
            self.bus.add_signal_receiver(
                on_properties_changed,
                signal_name="PropertiesChanged",
                dbus_interface=DBUS_PROPS_IFACE,
                path=active_con_path
            )
        except Exception as e:
            rospy.logwarn(f"Failed to subscribe to connection signals: {e}. Falling back to polling.")
            # If signal subscription fails, logic will just poll due to the loop structure below by defaulting timeout=0.5 on wait
            
        start_time = time.time()
        final_state = 0
        success = False
        message = "Timeout"

        try:
            while (time.time() - start_time) < timeout:
                if check_cancel and not check_cancel():
                    message = "Preempted"
                    return False, message

                # Check current state
                try:
                    ac_proxy = self.bus.get_object(NM_BUS_NAME, active_con_path)
                    ac_props = dbus.Interface(ac_proxy, DBUS_PROPS_IFACE)
                    state = ac_props.Get(NM_ActiveConnection_IFACE, "State")
                    
                    # StateReason may not exist in older NetworkManager versions
                    try:
                        state_reason = ac_props.Get(NM_ActiveConnection_IFACE, "StateReason")
                    except:
                        state_reason = 0  # Unknown
                        
                except Exception as e:
                    # Object disappeared
                    rospy.logwarn(f"Connection object disappeared: {e}")
                    state = 0
                    state_reason = 0
                
                if state != final_state:
                     reason_str = STATE_REASON_MAP.get(state_reason, f"Unknown ({state_reason})")
                     rospy.loginfo(f"Connection State Update: {state} (Reason: {reason_str})")
                     final_state = state
                
                if state == 2: # Activated
                    success = True
                    message = "Connection successful"
                    break
                
                if state == 4: # Deactivated/Failed
                    reason_str = STATE_REASON_MAP.get(state_reason, f"Code {state_reason}")
                    success = False
                    message = f"Connection failed: {reason_str}"
                    break
                    
                if state == 0 and (time.time() - start_time) > 2.0: 
                    # If state is 0 (Unknown) for > 2 seconds, the object probably disappeared
                    # BUT: NetworkManager sometimes replaces our connection with an existing profile
                    # Check if we're actually connected to the target SSID before declaring failure
                    reason_str = STATE_REASON_MAP.get(state_reason, f"Code {state_reason}")
                    rospy.loginfo(f"Connection object disappeared. Checking if actually connected...")
                    
                    # Try to find if we're now connected to this SSID
                    # We need to extract the SSID from the original connection attempt
                    # Since we don't have it here, we'll just break and let the caller verify
                    success = False
                    message = f"Connection object disappeared: {reason_str}"
                    break

                # Wait for signal or timeout (allow periodic checking for cancel/timeout)
                state_changed.wait(timeout=0.5)
                state_changed.clear()
                
        except Exception as e:
            message = f"Error during wait: {e}"
            success = False
        finally:
            # Cleanup signal receiver
            try:
                self.bus.remove_signal_receiver(
                    on_properties_changed,
                    signal_name="PropertiesChanged",
                    dbus_interface=DBUS_PROPS_IFACE,
                    path=active_con_path
                )
            except:
                pass
                
        return success, message

    def start_hotspot(self, ssid, password, check_cancel=None):
        # Validation
        if not ssid:
             return False, "SSID cannot be empty"
        if password and len(password) < 8:
             return False, "Password must be at least 8 characters"

        # Ensure enabled
        success, msg = self.set_wifi_enabled(True, check_cancel=check_cancel)
        if not success:
            return False, f"Failed to enable WiFi: {msg}"

        # Check for existing profile FIRST
        existing_con_path = self._find_connection_by_ssid(ssid)
        if existing_con_path:
            rospy.loginfo(f"Found existing Hotspot profile for '{ssid}' at {existing_con_path}. Reusing...")
            # Ideally we check if it is 'ap' mode, but usually ssid implies intent here given the cleanup script
            try:
                self.nm.ActivateConnection(existing_con_path, self.wifi_device_path, "/")
                return True, "Hotspot started (reused profile)"
            except Exception as e:
                rospy.logwarn(f"Failed to reuse hotspot profile: {e}. Trying to create new...")

        # If not found or failed to reuse, create new
        # self._delete_existing_connections(ssid) # No need to delete if we trust _find, but maybe safer to cleanup duplicates if found multiple? 
        # Actually _find returns the *first* match. If we have duplicates, we might want to clean them up, 
        # but the user's issue is CREATION of duplicates. 
        # Let's just create if not found.

        s_con = {
            'id': f"ROS_Hotspot_{ssid}",
            'type': '802-11-wireless',
            'uuid': str(uuid.uuid4()),
            'autoconnect': False
        }
        s_wifi = {
            'ssid': dbus.ByteArray(ssid.encode('utf-8')),
            'mode': 'ap'
        }
        s_ip4 = {'method': 'shared'}
        
        connection = {
            'connection': s_con,
            '802-11-wireless': s_wifi,
            'ipv4': s_ip4
        }

        if password:
            s_sec = {
                'key-mgmt': 'wpa-psk',
                'psk': password
            }
            connection['802-11-wireless-security'] = s_sec
            
        try:
            self.nm.AddAndActivateConnection(connection, self.wifi_device_path, "/")
            return True, "Hotspot started"
        except Exception as e:
            return False, f"Hotspot failed: {e}"

    def stop_hotspot(self):
        try:
            active_cons = self.props.Get(NM_IFACE, "ActiveConnections")
            found = False
            for ac_path in active_cons:
                try:
                    ac_proxy = self.bus.get_object(NM_BUS_NAME, ac_path)
                    ac_props = dbus.Interface(ac_proxy, DBUS_PROPS_IFACE)
                    
                    # Check if this connection is using our wifi device
                    devices = ac_props.Get(NM_ActiveConnection_IFACE, "Devices")
                    if self.wifi_device_path not in devices:
                        continue
                    
                    # Check if it is an AP connection
                    con_path = ac_props.Get(NM_ActiveConnection_IFACE, "Connection")
                    con_proxy = self.bus.get_object(NM_BUS_NAME, con_path)
                    # FIX: Use NM_CONNECTION_IFACE
                    con_settings_iface = dbus.Interface(con_proxy, NM_CONNECTION_IFACE)
                    settings = con_settings_iface.GetSettings()
                    
                    if '802-11-wireless' in settings:
                        mode = settings['802-11-wireless'].get('mode', 'infrastructure')
                        if mode == 'ap':
                            # It is a hotspot, deactivate it
                            self.nm.DeactivateConnection(ac_path)
                            found = True
                except:
                    continue
            
            if found:
                # Wait for deactivation to complete
                start_wait = time.time()
                while time.time() - start_wait < 5.0:
                    if not self.is_hotspot_active():
                        return True, "Hotspot stopped"
                    time.sleep(0.2)
                
                # If we are here, it might still be active?
                # Final check
                if not self.is_hotspot_active():
                    return True, "Hotspot stopped"
                else:
                    return False, "Hotspot stop command sent, but device still reports active AP"
            else:
                return True, "No active hotspot found to stop"
        except Exception as e:
            return False, f"Stop hotspot failed: {e}"

    def _find_connection_by_ssid(self, ssid):
        """
        Finds the first existing connection path that matches the given SSID.
        Returns: object path or None
        """
        try:
            settings_proxy = self.bus.get_object(NM_BUS_NAME, NM_SETTINGS_OBJ_PATH)
            settings = dbus.Interface(settings_proxy, NM_SETTINGS_IFACE)
            connections = settings.ListConnections()
            
            for con_path in connections:
                try:
                    con_proxy = self.bus.get_object(NM_BUS_NAME, con_path)
                    # FIX: Use NM_CONNECTION_IFACE to get settings from a connection object
                    con_settings = dbus.Interface(con_proxy, NM_CONNECTION_IFACE).GetSettings()
                    
                    # Check SSID match
                    if '802-11-wireless' in con_settings:
                        s_wifi = con_settings['802-11-wireless']
                        if 'ssid' in s_wifi:
                            current_ssid = bytearray(s_wifi['ssid']).decode('utf-8', errors='ignore')
                            if current_ssid == ssid:
                                rospy.loginfo(f"Found match: '{current_ssid}' == '{ssid}'")
                                return con_path
                except Exception as e:
                    continue
            rospy.loginfo(f"No match found for '{ssid}' in {len(connections)} connections.")
            return None
        except Exception as e:
            rospy.logwarn(f"Failed to search for connections: {e}")
            return None
            
    def _delete_existing_connections(self, ssid):
        """
        Deletes any existing connection profiles that match the given SSID.
        """
        try:
            settings_proxy = self.bus.get_object(NM_BUS_NAME, NM_SETTINGS_OBJ_PATH)
            settings = dbus.Interface(settings_proxy, NM_SETTINGS_IFACE)
            connections = settings.ListConnections()
            
            for con_path in connections:
                try:
                    con_proxy = self.bus.get_object(NM_BUS_NAME, con_path)
                    # FIX: Use NM_CONNECTION_IFACE
                    con_settings = dbus.Interface(con_proxy, NM_CONNECTION_IFACE).GetSettings()
                    
                    # Check SSID match
                    if '802-11-wireless' in con_settings:
                        s_wifi = con_settings['802-11-wireless']
                        if 'ssid' in s_wifi:
                            current_ssid = bytearray(s_wifi['ssid']).decode('utf-8', errors='ignore')
                            if current_ssid == ssid:
                                rospy.loginfo(f"Deleting existing connection profile for '{ssid}' at {con_path}")
                                con_proxy = self.bus.get_object(NM_BUS_NAME, con_path)
                                con_iface = dbus.Interface(con_proxy, NM_CONNECTION_IFACE)
                                con_iface.Delete()
                except Exception:
                    continue
        except Exception as e:
            rospy.logwarn(f"Failed to cleanup connections: {e}")
