import logging
import asyncio
from typing import Optional, Dict, List, Any
from tenacity import retry, stop_after_attempt, wait_exponential
from pymobiledevice3.services.dvt.dvt_secure_socket_proxy import DvtSecureSocketProxyService
from pymobiledevice3.services.dvt.instruments.process_control import ProcessControl
from pymobiledevice3.services.dvt.instruments.sysmontap import Sysmontap
from pymobiledevice3.services.dvt.instruments.screenshot import Screenshot
from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation
from pymobiledevice3.services.simulate_location import DtSimulateLocation
from pymobiledevice3.services.diagnostics import DiagnosticsService
from pymobiledevice3.services.installation_proxy import InstallationProxyService

# --- PLACEHOLDER IMPORTS (Assume these classes are defined elsewhere) ---
# from models import DeviceInfo, DeviceStatistics
# from tunnel_manager import TunnelManager
# from config import settings
# -----------------------------------------------------------------------

# Placeholder classes/objects for execution context (Replace with your actual imports)
class DeviceInfo:
    def __init__(self, udid, name=None, product_type=None, product_version=None, total_memory=None, rsd_host=None, rsd_port=None, tunnel_active=False):
        self.udid = udid
        self.name = name
        self.product_type = product_type
        self.product_version = product_version
        self.total_memory = total_memory
        self.rsd_host = rsd_host
        self.rsd_port = rsd_port
        self.tunnel_active = tunnel_active
class DeviceStatistics:
    def __init__(self, cpuUsage, totalMemoryUsage, batteryLevel=None, appCpuUsage=None, appMemoryUsage=None):
        self.cpuUsage = cpuUsage
        self.totalMemoryUsage = totalMemoryUsage
        self.batteryLevel = batteryLevel
        self.appCpuUsage = appCpuUsage
        self.appMemoryUsage = appMemoryUsage
class Settings:
    max_retries = 3
    retry_delay = 2
settings = Settings()
# -----------------------------------------------------------------------

logger = logging.getLogger(__name__)

# iPhone model to total memory mapping (in bytes)
# Sources: https://9to5mac.com/2023/11/18/iphone-ram-list/
#          https://www.gsmarena.com/
#          https://gist.github.com/adamawolf/3048717
IPHONE_MEMORY_MAP: Dict[str, int] = {
    # iPhone (2007) - 128 MB
    "iPhone1,1": 128 * 1024 * 1024,
    # iPhone 3G - 128 MB
    "iPhone1,2": 128 * 1024 * 1024,
    # iPhone 3GS - 256 MB
    "iPhone2,1": 256 * 1024 * 1024,
    # iPhone 4 - 512 MB
    "iPhone3,1": 512 * 1024 * 1024,
    "iPhone3,2": 512 * 1024 * 1024,
    "iPhone3,3": 512 * 1024 * 1024,
    # iPhone 4S - 512 MB
    "iPhone4,1": 512 * 1024 * 1024,
    # iPhone 5 - 1 GB
    "iPhone5,1": 1 * 1024 * 1024 * 1024,
    "iPhone5,2": 1 * 1024 * 1024 * 1024,
    # iPhone 5C - 1 GB
    "iPhone5,3": 1 * 1024 * 1024 * 1024,
    "iPhone5,4": 1 * 1024 * 1024 * 1024,
    # iPhone 5S - 1 GB
    "iPhone6,1": 1 * 1024 * 1024 * 1024,
    "iPhone6,2": 1 * 1024 * 1024 * 1024,
    # iPhone 6 - 1 GB
    "iPhone7,2": 1 * 1024 * 1024 * 1024,
    # iPhone 6 Plus - 1 GB
    "iPhone7,1": 1 * 1024 * 1024 * 1024,
    # iPhone 6s - 2 GB
    "iPhone8,1": 2 * 1024 * 1024 * 1024,
    # iPhone 6s Plus - 2 GB
    "iPhone8,2": 2 * 1024 * 1024 * 1024,
    # iPhone SE (1st gen) - 2 GB
    "iPhone8,4": 2 * 1024 * 1024 * 1024,
    # iPhone 7 - 2 GB
    "iPhone9,1": 2 * 1024 * 1024 * 1024,
    "iPhone9,3": 2 * 1024 * 1024 * 1024,
    # iPhone 7 Plus - 3 GB
    "iPhone9,2": 3 * 1024 * 1024 * 1024,
    "iPhone9,4": 3 * 1024 * 1024 * 1024,
    # iPhone 8 - 2 GB
    "iPhone10,1": 2 * 1024 * 1024 * 1024,
    "iPhone10,4": 2 * 1024 * 1024 * 1024,
    # iPhone 8 Plus - 3 GB
    "iPhone10,2": 3 * 1024 * 1024 * 1024,
    "iPhone10,5": 3 * 1024 * 1024 * 1024,
    # iPhone X - 3 GB
    "iPhone10,3": 3 * 1024 * 1024 * 1024,
    "iPhone10,6": 3 * 1024 * 1024 * 1024,
    # iPhone XS - 4 GB
    "iPhone11,2": 4 * 1024 * 1024 * 1024,
    # iPhone XS Max - 4 GB
    "iPhone11,4": 4 * 1024 * 1024 * 1024,
    "iPhone11,6": 4 * 1024 * 1024 * 1024,
    # iPhone XR - 3 GB
    "iPhone11,8": 3 * 1024 * 1024 * 1024,
    # iPhone 11 - 4 GB
    "iPhone12,1": 4 * 1024 * 1024 * 1024,
    # iPhone 11 Pro - 4 GB
    "iPhone12,3": 4 * 1024 * 1024 * 1024,
    # iPhone 11 Pro Max - 4 GB
    "iPhone12,5": 4 * 1024 * 1024 * 1024,
    # iPhone SE (2nd gen) - 3 GB
    "iPhone12,8": 3 * 1024 * 1024 * 1024,
    # iPhone 12 mini - 4 GB
    "iPhone13,1": 4 * 1024 * 1024 * 1024,
    # iPhone 12 - 4 GB
    "iPhone13,2": 4 * 1024 * 1024 * 1024,
    # iPhone 12 Pro - 6 GB
    "iPhone13,3": 6 * 1024 * 1024 * 1024,
    # iPhone 12 Pro Max - 6 GB
    "iPhone13,4": 6 * 1024 * 1024 * 1024,
    # iPhone 13 Pro - 6 GB
    "iPhone14,2": 6 * 1024 * 1024 * 1024,
    # iPhone 13 Pro Max - 6 GB
    "iPhone14,3": 6 * 1024 * 1024 * 1024,
    # iPhone 13 mini - 4 GB
    "iPhone14,4": 4 * 1024 * 1024 * 1024,
    # iPhone 13 - 4 GB
    "iPhone14,5": 4 * 1024 * 1024 * 1024,
    # iPhone SE (3rd gen) - 4 GB
    "iPhone14,6": 4 * 1024 * 1024 * 1024,
    # iPhone 14 - 6 GB
    "iPhone14,7": 6 * 1024 * 1024 * 1024,
    # iPhone 14 Plus - 6 GB
    "iPhone14,8": 6 * 1024 * 1024 * 1024,
    # iPhone 14 Pro - 6 GB
    "iPhone15,2": 6 * 1024 * 1024 * 1024,
    # iPhone 14 Pro Max - 6 GB
    "iPhone15,3": 6 * 1024 * 1024 * 1024,
    # iPhone 15 - 6 GB
    "iPhone15,4": 6 * 1024 * 1024 * 1024,
    # iPhone 15 Plus - 6 GB
    "iPhone15,5": 6 * 1024 * 1024 * 1024,
    # iPhone 15 Pro - 8 GB
    "iPhone16,1": 8 * 1024 * 1024 * 1024,
    # iPhone 15 Pro Max - 8 GB
    "iPhone16,2": 8 * 1024 * 1024 * 1024,
    # iPhone 16 Pro - 8 GB
    "iPhone17,1": 8 * 1024 * 1024 * 1024,
    # iPhone 16 Pro Max - 8 GB
    "iPhone17,2": 8 * 1024 * 1024 * 1024,
    # iPhone 16 - 8 GB
    "iPhone17,3": 8 * 1024 * 1024 * 1024,
    # iPhone 16 Plus - 8 GB
    "iPhone17,4": 8 * 1024 * 1024 * 1024,
    # iPhone 16e - 8 GB
    "iPhone17,5": 8 * 1024 * 1024 * 1024,
    # iPhone 17 Pro - 12 GB
    "iPhone18,1": 12 * 1024 * 1024 * 1024,
    # iPhone 17 Pro Max - 12 GB
    "iPhone18,2": 12 * 1024 * 1024 * 1024,
    # iPhone 17 - 12 GB
    "iPhone18,3": 12 * 1024 * 1024 * 1024,
    # iPhone 17 Air - 12 GB
    "iPhone18,4": 12 * 1024 * 1024 * 1024,
}

IPHONE_CORE_COUNT_MAP: Dict[str, int] = {
    # iPhone 6s / SE (1st) / 6s Plus (A9) - 2 Cores
    "iPhone8,1": 2, "iPhone8,2": 2, "iPhone8,4": 2,
    # iPhone 7 / 7 Plus (A10) - 4 Cores
    "iPhone9,1": 4, "iPhone9,3": 4, "iPhone9,2": 4, "iPhone9,4": 4,
    # iPhone 8 / 8 Plus / X (A11) - 6 Cores
    "iPhone10,1": 6, "iPhone10,4": 6, "iPhone10,2": 6, "iPhone10,5": 6, "iPhone10,3": 6, "iPhone10,6": 6,
    # iPhone XS / XS Max / XR (A12) - 6 Cores
    "iPhone11,2": 6, "iPhone11,4": 6, "iPhone11,6": 6, "iPhone11,8": 6,
    # iPhone 11 Series (A13) - 6 Cores
    "iPhone12,1": 6, "iPhone12,3": 6, "iPhone12,5": 6, "iPhone12,8": 6,
    # iPhone 12 Series (A14) - 6 Cores
    "iPhone13,1": 6, "iPhone13,2": 6, "iPhone13,3": 6, "iPhone13,4": 6,
    # iPhone 13 Series (A15) - 6 Cores
    "iPhone14,4": 6, "iPhone14,5": 6, "iPhone14,2": 6, "iPhone14,3": 6, "iPhone14,6": 6, "iPhone14,7": 6, "iPhone14,8": 6,
    # iPhone 14 Series (A15/A16) - 6 Cores
    "iPhone15,2": 6, "iPhone15,3": 6, "iPhone15,4": 6, "iPhone15,5": 6,
    # iPhone 15 Series (A16/A17 Pro) - 6 Cores
    "iPhone16,1": 6, "iPhone16,2": 6, "iPhone16,3": 6, "iPhone16,4": 6,
    # iPhone 16 Series - 6 Cores
    "iPhone17,1": 6, "iPhone17,2": 6, "iPhone17,3": 6, "iPhone17,4": 6, "iPhone17,5": 6,
    # Varsayılan olarak listede olmayan yeni cihazlar için 6 kabul edeceğiz.
}

class DeviceManager:
    """Manages iOS device operations."""

    def __init__(self, tunnel_manager): # Type hint: tunnel_manager: TunnelManager
        self.tunnel_manager = tunnel_manager

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def get_device_info(self, udid: str) -> DeviceInfo:
        """
        Get detailed information about a device.
        
        Note: The retry decorator will re-raise the final exception if all retries fail.
        """
        tunnel = self.tunnel_manager.get_tunnel(udid)
        # Check 1: Ensure tunnel is active before proceeding.
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            # Get device information from RSD (run in thread as it's blocking)
            def get_info():
                # RSD has all_values property directly
                return tunnel.rsd.all_values

            device_values = await asyncio.to_thread(get_info)
            product_type = device_values.get("ProductType")
            total_memory = IPHONE_MEMORY_MAP.get(product_type)

            # Return a DeviceInfo object with all non-null values
            return DeviceInfo(
                udid=udid,
                name=device_values.get("DeviceName"),
                product_type=product_type,
                product_version=device_values.get("ProductVersion"),
                total_memory=total_memory,
                # rsd_host, rsd_port, and tunnel_active are pulled directly from the active tunnel
                rsd_host=tunnel.host, 
                rsd_port=tunnel.port,
                tunnel_active=tunnel.active,
            )

        except Exception as e:
            logger.error(f"Error getting device info for {udid}: {e}")
            # The @retry(reraise=True) decorator is handling the re-raising if retries fail.
            # We must re-raise here to allow the retry logic to function.
            raise

    async def get_all_devices(self) -> Dict[str, DeviceInfo]:
        """Get information about all connected devices."""
        devices = {}

        for udid, tunnel in self.tunnel_manager.get_all_tunnels().items():
            # Check 1: Ensure tunnel is active before calling get_device_info
            if not tunnel or not tunnel.active:
                logger.warning(f"Skipping device {udid}: Tunnel is invalid or inactive.")
                devices[udid] = DeviceInfo(
                    udid=udid,
                    rsd_host=getattr(tunnel, 'host', None), # Use getattr for safety
                    rsd_port=getattr(tunnel, 'port', None),
                    tunnel_active=False,
                )
                continue
                
            try:
                device_info = await self.get_device_info(udid)
                devices[udid] = device_info
            except Exception as e:
                # This block handles exceptions after get_device_info has exhausted its retries.
                logger.error(f"Error getting info for device {udid} after retries: {e}")
                # Include basic info even if detailed fetch fails, ensuring rsd_host/port are captured.
                devices[udid] = DeviceInfo(
                    udid=udid,
                    # These values are pulled from the tunnel object, which is known to exist here
                    rsd_host=tunnel.host,
                    rsd_port=tunnel.port,
                    tunnel_active=tunnel.active,
                )

        return devices

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )

    async def get_device_statistics(
        self, udid: str, bundle_id: Optional[str] = None
    ) -> DeviceStatistics:
        """Get CPU, memory, and battery statistics for a device."""
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            product_type = tunnel.rsd.all_values.get("ProductType", "Unknown")
            
            core_count = IPHONE_CORE_COUNT_MAP.get(product_type, 6)
            
            logger.debug(f"Device {udid} ({product_type}) has {core_count} cores.")

            # Get system statistics using Sysmontap (run in thread as it's blocking)
            def get_stats():
                dvt = DvtSecureSocketProxyService(tunnel.rsd)
                dvt.perform_handshake()

                with Sysmontap(dvt) as sysmontap:
                    process_iter = sysmontap.iter_processes()
                    next(process_iter) 
                    processes = next(process_iter) 

                    cpu_usage_raw = 0.0
                    total_memory_mb = 0.0
                    app_cpu_usage = None
                    app_memory_mb = None

                    for process in processes:
                        process_cpu = process.get("cpuUsage") or 0.0
                        cpu_usage_raw += process_cpu
                        
                        memory_bytes = process.get("physFootprint") or 0
                        total_memory_mb += memory_bytes / (1024 * 1024)

                        if bundle_id and process.get("bundleIdentifier") == bundle_id:
                            # Uygulama CPU'sunu da normalize etmek isteyebilirsiniz, 
                            # ancak genelde App CPU'su çekirdek bazlı (örn: %120) görmek istenir.
                            # Eğer App CPU'sunu da %100 üzerinden istiyorsanız burayı da bölün.
                            app_cpu_usage = process_cpu 
                            app_memory_mb = memory_bytes / (1024 * 1024)
                    # Ham toplamı çekirdek sayısına bölüyoruz.
                    normalized_cpu_usage = cpu_usage_raw / core_count

                    return normalized_cpu_usage, total_memory_mb, app_cpu_usage, app_memory_mb

            # Get battery level
            def get_battery():
                try:
                    diagnostics = DiagnosticsService(tunnel.rsd)
                    battery_info = diagnostics.get_battery()
                    if battery_info and len(battery_info) > 0:
                        return battery_info.get("CurrentCapacity")
                    return None
                except Exception as e:
                    logger.warning(f"Could not get battery level for {udid}: {e}")
                    return None

            cpu_usage, total_memory_mb, app_cpu_usage, app_memory_mb = await asyncio.to_thread(get_stats)
            battery_level = await asyncio.to_thread(get_battery)

            return DeviceStatistics(
                cpuUsage=round(cpu_usage, 2), 
                totalMemoryUsage=round(total_memory_mb, 2),
                batteryLevel=battery_level,
                appCpuUsage=round(app_cpu_usage, 2) if app_cpu_usage is not None else None,
                appMemoryUsage=round(app_memory_mb, 2) if app_memory_mb is not None else None,
            ) 

        except Exception as e:
            logger.error(f"Error getting statistics for {udid}: {e}")
            raise
    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def launch_app(self, udid: str, bundle_id: str) -> bool:
        """Launch an app on a device."""
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            # Use ProcessControl to launch the app (run in thread as it's blocking)
            def launch():
                # Create DVT secure socket proxy for DVT instruments
                dvt = DvtSecureSocketProxyService(tunnel.rsd)
                dvt.perform_handshake()

                process_control = ProcessControl(dvt)
                pid = process_control.launch(
                    bundle_id=bundle_id,
                    arguments=[],
                    kill_existing=True,
                    start_suspended=False,
                    environment={},
                )
                return pid

            pid = await asyncio.to_thread(launch)

            if pid:
                logger.info(f"Successfully launched {bundle_id} on {udid} with PID {pid}")
                return True
            else:
                logger.error(f"Failed to launch {bundle_id} on {udid}")
                return False

        except Exception as e:
            logger.error(f"Error launching app {bundle_id} on {udid}: {e}")
            raise

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def set_location(self, udid: str, latitude: float, longitude: float) -> bool:
        """Set the location for a device.

        Uses DVT LocationSimulation for iOS 17+ and DtSimulateLocation for older iOS.
        """
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            # NOTE: Assuming tunnel has an attribute 'is_ios17_or_newer'
            if getattr(tunnel, 'is_ios17_or_newer', False): 
                # iOS 17+: Use DVT LocationSimulation
                def set_loc_dvt():
                    dvt = DvtSecureSocketProxyService(tunnel.rsd)
                    dvt.perform_handshake()
                    location_sim = LocationSimulation(dvt)
                    location_sim.set(latitude, longitude)

                await asyncio.to_thread(set_loc_dvt)
                logger.info(f"Successfully set location for {udid} to ({latitude}, {longitude}) via DVT")
            else:
                # Older iOS: Use DtSimulateLocation with lockdown
                def set_loc_lockdown():
                    # NOTE: Assuming tunnel has an attribute 'lockdown'
                    dt_simulate = DtSimulateLocation(tunnel.lockdown)
                    dt_simulate.set(latitude, longitude)

                await asyncio.to_thread(set_loc_lockdown)
                logger.info(f"Successfully set location for {udid} to ({latitude}, {longitude}) via lockdown")

            return True

        except Exception as e:
            logger.error(f"Error setting location for {udid}: {e}")
            raise

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def clear_location(self, udid: str) -> bool:
        """Clear the simulated location for a device.

        Uses DVT LocationSimulation for iOS 17+ and DtSimulateLocation for older iOS.
        """
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            # NOTE: Assuming tunnel has an attribute 'is_ios17_or_newer'
            if getattr(tunnel, 'is_ios17_or_newer', False): 
                # iOS 17+: Use DVT LocationSimulation
                def clear_loc_dvt():
                    dvt = DvtSecureSocketProxyService(tunnel.rsd)
                    dvt.perform_handshake()
                    location_sim = LocationSimulation(dvt)
                    location_sim.clear()

                await asyncio.to_thread(clear_loc_dvt)
                logger.info(f"Successfully cleared location for {udid} via DVT")
            else:
                # Older iOS: Use DtSimulateLocation with lockdown
                def clear_loc_lockdown():
                    # NOTE: Assuming tunnel has an attribute 'lockdown'
                    dt_simulate = DtSimulateLocation(tunnel.lockdown)
                    dt_simulate.clear()

                await asyncio.to_thread(clear_loc_lockdown)
                logger.info(f"Successfully cleared location for {udid} via lockdown")

            return True

        except Exception as e:
            logger.error(f"Error clearing location for {udid}: {e}")
            raise

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def list_apps(self, udid: str) -> Dict[str, Any]:
        """List all installed apps on a device."""
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            def get_apps():
                installation_proxy = InstallationProxyService(tunnel.rsd)
                return installation_proxy.get_apps("User")

            apps = await asyncio.to_thread(get_apps)

            logger.info(f"Successfully listed {len(apps)} apps on {udid}")
            return apps

        except Exception as e:
            logger.error(f"Error listing apps on {udid}: {e}")
            raise

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def install_app(self, udid: str, ipa_path: str) -> bool:
        """Install an IPA on a device."""
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            def install():
                installation_proxy = InstallationProxyService(tunnel.rsd)
                installation_proxy.install_from_local(ipa_path)

            await asyncio.to_thread(install)

            logger.info(f"Successfully installed {ipa_path} on {udid}")
            return True

        except Exception as e:
            logger.error(f"Error installing app {ipa_path} on {udid}: {e}")
            raise

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def uninstall_apps(self, udid: str, bundle_ids: List[str]) -> Dict[str, bool]:
        """Uninstall apps from a device."""
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        results = {}

        for bundle_id in bundle_ids:
            try:
                def uninstall():
                    installation_proxy = InstallationProxyService(tunnel.rsd)
                    installation_proxy.uninstall(bundle_id)

                await asyncio.to_thread(uninstall)

                logger.info(f"Successfully uninstalled {bundle_id} from {udid}")
                results[bundle_id] = True

            except Exception as e:
                logger.error(f"Error uninstalling {bundle_id} from {udid}: {e}")
                results[bundle_id] = False

        return results

    @retry(
        stop=stop_after_attempt(settings.max_retries),
        wait=wait_exponential(multiplier=settings.retry_delay, min=1, max=10),
        reraise=True,
    )
    async def get_screenshot(self, udid: str) -> bytes:
        """Get a screenshot from a device.

        Args:
            udid: Device UDID

        Returns:
            PNG image bytes
        """
        tunnel = self.tunnel_manager.get_tunnel(udid)
        if not tunnel or not tunnel.active:
            raise ValueError(f"Device {udid} not found or tunnel inactive")

        try:
            def capture_screenshot():
                dvt = DvtSecureSocketProxyService(tunnel.rsd)
                dvt.perform_handshake()
                screenshot = Screenshot(dvt)
                return screenshot.get_screenshot()

            image_data = await asyncio.to_thread(capture_screenshot)

            logger.info(f"Successfully captured screenshot from {udid}")
            return image_data

        except Exception as e:
            logger.error(f"Error capturing screenshot from {udid}: {e}")
            raise
