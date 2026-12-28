#!/usr/bin/env python3
"""
PinballUX Setup GUI
Configuration tool for PinballUX with display, input, and VPX settings
"""

import sys
import os
from pathlib import Path
from typing import Dict, Optional
import ssl
import tempfile
import urllib.request
import zipfile
import tarfile
import shutil

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTabWidget, QFormLayout,
    QSpinBox, QCheckBox, QGroupBox, QFileDialog, QMessageBox,
    QComboBox, QListWidget, QListWidgetItem, QScrollArea, QProgressBar,
    QTextEdit
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QKeySequence

# Add the project root to Python path
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, project_root)

# Handle both development and installed import paths
try:
    from pinballux.src.core.config import Config, MonitorConfig
    from pinballux.src.core import platform_support
    from pinballux.src.core.process_env import clean_child_environment
except ModuleNotFoundError:
    from src.core.config import Config, MonitorConfig
    from src.core import platform_support
    from src.core.process_env import clean_child_environment
import pygame
import shutil
from datetime import datetime
import configparser

# Import the gamecontroller manager
try:
    from gamecontroller_manager import GameControllerManager
    from dmd_position_calculator import DMDPositionCalculator
except ImportError:
    # If not in Python path, try relative import
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from gamecontroller_manager import GameControllerManager
    from dmd_position_calculator import DMDPositionCalculator


class VPXIniManager:
    """Manager for reading/writing VPinballX.ini files"""

    def __init__(self, ini_path: Optional[Path] = None):
        """Initialize with optional custom ini path"""
        if ini_path is None:
            # Default VPX path
            ini_path = Path.home() / ".vpinball" / "VPinballX.ini"
        self.ini_path = Path(ini_path)

    def read_display_config(self, display_type: str) -> Dict[str, any]:
        """Read display configuration from VPinballX.ini"""
        if not self.ini_path.exists():
            return {}

        try:
            with open(self.ini_path, 'r') as f:
                lines = f.readlines()

            config = {}

            # Map display types to VPX ini keys
            key_mapping = {
                'playfield': {
                    'x': 'WindowPosX',
                    'y': 'WindowPosY',
                    'width': 'Width',
                    'height': 'Height'
                },
                'backglass': {
                    'x': 'B2SBackglassX',
                    'y': 'B2SBackglassY',
                    'width': 'B2SBackglassWidth',
                    'height': 'B2SBackglassHeight',
                    'rotation': 'B2SBackglassRotation'
                },
                'dmd': {
                    'x': 'PinMAMEWindowX',
                    'y': 'PinMAMEWindowY',
                    'width': 'PinMAMEWindowWidth',
                    'height': 'PinMAMEWindowHeight',
                    'rotation': 'PinMAMEWindowRotation'
                },
                'fulldmd': {
                    'x': 'FlexDMDWindowX',
                    'y': 'FlexDMDWindowY',
                    'width': 'FlexDMDWindowWidth',
                    'height': 'FlexDMDWindowHeight',
                    'rotation': 'FlexDMDWindowRotation'
                },
                'b2sdmd': {
                    'x': 'B2SDMDX',
                    'y': 'B2SDMDY',
                    'width': 'B2SDMDWidth',
                    'height': 'B2SDMDHeight',
                    'rotation': 'B2SDMDRotation'
                }
            }

            if display_type not in key_mapping:
                return {}

            keys = key_mapping[display_type]

            # Parse the file line by line
            for line in lines:
                line = line.strip()
                if '=' in line and not line.startswith(';'):
                    key_part = line.split('=')[0].strip()
                    value_part = line.split('=', 1)[1].strip()

                    for config_key, ini_key in keys.items():
                        if key_part == ini_key and value_part:
                            try:
                                config[config_key] = int(value_part)
                            except ValueError:
                                config[config_key] = value_part

            return config

        except Exception as e:
            print(f"Error reading VPinballX.ini: {e}")
            return {}

    def write_display_config(self, display_type: str, config: Dict[str, any]) -> bool:
        """Write display configuration to VPinballX.ini"""
        if not self.ini_path.exists():
            return False

        # Map display types to VPX ini keys
        key_mapping = {
            'playfield': {
                'x': 'WindowPosX',
                'y': 'WindowPosY',
                'width': 'Width',
                'height': 'Height'
            },
            'backglass': {
                'x': 'B2SBackglassX',
                'y': 'B2SBackglassY',
                'width': 'B2SBackglassWidth',
                'height': 'B2SBackglassHeight',
                'rotation': 'B2SBackglassRotation'
            },
            'dmd': {
                'x': 'PinMAMEWindowX',
                'y': 'PinMAMEWindowY',
                'width': 'PinMAMEWindowWidth',
                'height': 'PinMAMEWindowHeight',
                'rotation': 'PinMAMEWindowRotation'
            },
            'fulldmd': {
                'x': 'FlexDMDWindowX',
                'y': 'FlexDMDWindowY',
                'width': 'FlexDMDWindowWidth',
                'height': 'FlexDMDWindowHeight',
                'rotation': 'FlexDMDWindowRotation'
            },
            'b2sdmd': {
                'x': 'B2SDMDX',
                'y': 'B2SDMDY',
                'width': 'B2SDMDWidth',
                'height': 'B2SDMDHeight',
                'rotation': 'B2SDMDRotation'
            }
        }

        if display_type not in key_mapping:
            return False

        try:
            # Create backup
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = self.ini_path.parent / f"VPinballX.ini.backup_{timestamp}"
            shutil.copy2(self.ini_path, backup_path)

            # Read the file
            with open(self.ini_path, 'r') as f:
                lines = f.readlines()

            keys = key_mapping[display_type]
            updated_keys = set()

            # Update existing lines
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                if '=' in line_stripped and not line_stripped.startswith(';'):
                    key_part = line_stripped.split('=')[0].strip()

                    for config_key, ini_key in keys.items():
                        if key_part == ini_key and config_key in config:
                            value = config[config_key]
                            if value is not None and str(value).strip():
                                lines[i] = f"{ini_key} = {value}\n"
                                updated_keys.add(ini_key)
                            break

            # Add missing keys to [Standalone] section
            missing_keys = set(keys.values()) - updated_keys
            if missing_keys:
                # Find [Standalone] section
                standalone_idx = None
                next_section_idx = None

                for i, line in enumerate(lines):
                    if line.strip() == '[Standalone]':
                        standalone_idx = i
                    elif standalone_idx is not None and line.strip().startswith('['):
                        next_section_idx = i
                        break

                if standalone_idx is not None:
                    insert_idx = next_section_idx if next_section_idx else len(lines)

                    for config_key, ini_key in keys.items():
                        if ini_key in missing_keys and config_key in config:
                            value = config[config_key]
                            if value is not None and str(value).strip():
                                lines.insert(insert_idx, f"{ini_key} = {value}\n")

            # Write back
            with open(self.ini_path, 'w') as f:
                f.writelines(lines)

            return True

        except Exception as e:
            print(f"Error writing VPinballX.ini: {e}")
            return False

    def read_joystick_config(self) -> Dict[str, int]:
        """Read joystick button mappings from VPinballX.ini"""
        if not self.ini_path.exists():
            return {}

        try:
            with open(self.ini_path, 'r') as f:
                lines = f.readlines()

            # Map VPX ini keys to PinballUX actions
            vpx_to_ux_mapping = {
                'JoyLFlipKey': 'LEFT_FLIPPER',
                'JoyRFlipKey': 'RIGHT_FLIPPER',
                'JoyPlungerKey': 'PLUNGER',
                'JoyStartGameKey': 'START',
                'JoyAddCreditKey': 'MENU',
                'JoyLMagnaSave': 'LEFT_MAGNASAVE',
                'JoyRMagnaSave': 'RIGHT_MAGNASAVE',
                'JoyExitGameKey': 'EXIT_TABLE',
            }

            config = {}

            # Parse the file
            for line in lines:
                line = line.strip()
                if '=' in line and not line.startswith(';'):
                    key_part = line.split('=')[0].strip()
                    value_part = line.split('=', 1)[1].strip()

                    if key_part in vpx_to_ux_mapping and value_part:
                        try:
                            button_num = int(value_part)
                            ux_action = vpx_to_ux_mapping[key_part]
                            config[ux_action] = button_num
                        except ValueError:
                            pass

            return config

        except Exception as e:
            print(f"Error reading joystick config from VPinballX.ini: {e}")
            return {}

    def read_bgset(self) -> int:
        """Read BGSet value from VPinballX.ini

        Returns:
            0 for Desktop mode, 1 for Cabinet mode
        """
        if not self.ini_path.exists():
            return 0  # Default to Desktop

        try:
            with open(self.ini_path, 'r') as f:
                lines = f.readlines()

            # Parse the file
            for line in lines:
                line = line.strip()
                if '=' in line and not line.startswith(';'):
                    key_part = line.split('=')[0].strip()
                    value_part = line.split('=', 1)[1].strip()

                    if key_part == 'BGSet' and value_part:
                        try:
                            return int(value_part)
                        except ValueError:
                            return 0

            return 0  # Default to Desktop if not found

        except Exception as e:
            print(f"Error reading BGSet from VPinballX.ini: {e}")
            return 0

    def write_bgset(self, bgset: int) -> bool:
        """Write BGSet value to VPinballX.ini

        Args:
            bgset: 0 for Desktop mode, 1 for Cabinet mode

        Returns:
            True if successful, False otherwise
        """
        if not self.ini_path.exists():
            return False

        try:
            # Create backup
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = self.ini_path.parent / f"VPinballX.ini.backup_{timestamp}"
            shutil.copy2(self.ini_path, backup_path)

            # Read the file
            with open(self.ini_path, 'r') as f:
                lines = f.readlines()

            # Track if we updated an existing line
            updated = False

            # Update existing BGSet line
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                if '=' in line_stripped and not line_stripped.startswith(';'):
                    key_part = line_stripped.split('=')[0].strip()

                    if key_part == 'BGSet':
                        lines[i] = f"BGSet = {bgset}\n"
                        updated = True
                        break

            # If BGSet doesn't exist, add it to [Standalone] section
            if not updated:
                standalone_idx = None
                next_section_idx = None

                for i, line in enumerate(lines):
                    if line.strip() == '[Standalone]':
                        standalone_idx = i
                    elif standalone_idx is not None and line.strip().startswith('['):
                        next_section_idx = i
                        break

                if standalone_idx is not None:
                    insert_idx = next_section_idx if next_section_idx else len(lines)
                    lines.insert(insert_idx, f"BGSet = {bgset}\n")

            # Write back
            with open(self.ini_path, 'w') as f:
                f.writelines(lines)

            return True

        except Exception as e:
            print(f"Error writing BGSet to VPinballX.ini: {e}")
            return False


class ScreenResManager:
    """Manager for reading/writing ScreenRes.txt for B2S Server"""

    def __init__(self, screenres_path: Optional[Path] = None):
        """Initialize with optional custom ScreenRes.txt path"""
        if screenres_path is None:
            # Default B2S ScreenRes path
            screenres_path = Path.home() / ".vpinball" / "data" / "tables" / "ScreenRes.txt"
        self.screenres_path = Path(screenres_path)

    def write_screen_config(self, display_configs: Dict[str, Dict], screens: list) -> bool:
        """
        Write ScreenRes.txt from display configurations

        Args:
            display_configs: Dict with keys 'playfield', 'backglass', 'dmd', 'fulldmd', 'topper'
                            Each containing {'x', 'y', 'width', 'height', 'screen_number'}
            screens: List of screen info dicts with 'index', 'x', 'y', 'width', 'height'

        Returns:
            bool: True if successful, False otherwise
        """
        try:
            # Ensure directory exists
            self.screenres_path.parent.mkdir(parents=True, exist_ok=True)

            # Create backup if file exists
            if self.screenres_path.exists():
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_path = self.screenres_path.parent / f"ScreenRes.txt.backup_{timestamp}"
                shutil.copy2(self.screenres_path, backup_path)

            # Get configurations with defaults
            playfield = display_configs.get('playfield', {})
            backglass = display_configs.get('backglass', {})
            dmd = display_configs.get('dmd', {})
            fulldmd = display_configs.get('fulldmd', {})
            topper = display_configs.get('topper', {})

            # Build ScreenRes.txt content
            lines = []

            # Lines 1-2: Playfield width/height
            lines.append(str(playfield.get('width', 1920)))
            lines.append(str(playfield.get('height', 1080)))

            # Lines 3-4: Backglass width/height
            lines.append(str(backglass.get('width', 1920)))
            lines.append(str(backglass.get('height', 1080)))

            # Lines 5-7: Backglass monitor number and position
            bg_screen_num = backglass.get('screen_number', 0)
            lines.append(str(bg_screen_num))
            lines.append(str(backglass.get('x', 0)))
            lines.append(str(backglass.get('y', 0)))

            # Lines 8-11: DMD dimensions and position
            # Prefer fulldmd if available, otherwise use regular dmd
            dmd_config = fulldmd if fulldmd.get('width') else dmd
            lines.append(str(dmd_config.get('width', 0)))
            lines.append(str(dmd_config.get('height', 0)))
            lines.append(str(dmd_config.get('x', 0)))
            lines.append(str(dmd_config.get('y', 0)))

            # Lines 12-15: Topper dimensions and position
            lines.append(str(topper.get('width', 0)))
            lines.append(str(topper.get('height', 0)))
            lines.append(str(topper.get('x', 0)))
            lines.append(str(topper.get('y', 0)))

            # Line 16: BGSet (0 = default layout)
            lines.append('0')

            # Line 17+: Version comment
            lines.append(f'# Generated by PinballUX Setup - {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')

            # Write file
            with open(self.screenres_path, 'w') as f:
                f.write('\n'.join(lines) + '\n')

            return True

        except Exception as e:
            print(f"Error writing ScreenRes.txt: {e}")
            import traceback
            traceback.print_exc()
            return False

    def read_screen_config(self) -> Dict[str, any]:
        """Read existing ScreenRes.txt configuration"""
        if not self.screenres_path.exists():
            return {}

        try:
            with open(self.screenres_path, 'r') as f:
                lines = [line.strip() for line in f.readlines() if not line.strip().startswith('#')]

            if len(lines) < 16:
                return {}

            config = {
                'playfield': {
                    'width': int(lines[0]),
                    'height': int(lines[1])
                },
                'backglass': {
                    'width': int(lines[2]),
                    'height': int(lines[3]),
                    'screen_number': int(lines[4]),
                    'x': int(lines[5]),
                    'y': int(lines[6])
                },
                'dmd': {
                    'width': int(lines[7]),
                    'height': int(lines[8]),
                    'x': int(lines[9]),
                    'y': int(lines[10])
                },
                'topper': {
                    'width': int(lines[11]),
                    'height': int(lines[12]),
                    'x': int(lines[13]),
                    'y': int(lines[14])
                },
                'bgset': int(lines[15])
            }

            return config

        except Exception as e:
            print(f"Error reading ScreenRes.txt: {e}")
            return {}


class KeyCaptureButton(QPushButton):
    """Button that captures keyboard input"""

    def __init__(self, current_key: str = ""):
        super().__init__(current_key or "Click to set key")
        self.current_key = current_key
        self.capturing = False
        self.clicked.connect(self.start_capture)

    def start_capture(self):
        """Start capturing key presses"""
        self.capturing = True
        self.setText("Press a key...")
        self.setStyleSheet("background-color: #ffeb3b;")

    def keyPressEvent(self, event):
        """Capture key press"""
        if self.capturing:
            # Use text() to get the actual key name which includes left/right modifiers
            key_text = event.text()

            # For modifier keys and special keys, use the key name
            if not key_text or event.key() in [Qt.Key.Key_Shift, Qt.Key.Key_Control, Qt.Key.Key_Alt,
                                                Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter,
                                                Qt.Key.Key_Tab, Qt.Key.Key_Space, Qt.Key.Key_Backspace,
                                                Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down]:
                # Get native scan code to differentiate left/right modifiers
                scan_code = event.nativeScanCode()

                # Map native scan codes for left/right shift (Linux X11)
                if event.key() == Qt.Key.Key_Shift:
                    if scan_code == 50:  # Left Shift
                        key = "Shift_L"
                    elif scan_code == 62:  # Right Shift
                        key = "Shift_R"
                    else:
                        key = "Shift"
                elif event.key() == Qt.Key.Key_Control:
                    if scan_code == 37:  # Left Control
                        key = "Control_L"
                    elif scan_code == 105:  # Right Control
                        key = "Control_R"
                    else:
                        key = "Control"
                elif event.key() == Qt.Key.Key_Alt:
                    if scan_code == 64:  # Left Alt
                        key = "Alt_L"
                    elif scan_code == 108:  # Right Alt
                        key = "Alt_R"
                    else:
                        key = "Alt"
                else:
                    key = QKeySequence(event.key()).toString()
            else:
                key = key_text

            self.current_key = key
            self.setText(key)
            self.capturing = False
            self.setStyleSheet("")
        else:
            super().keyPressEvent(event)


class JoystickButton(QPushButton):
    """Button that captures joystick button presses"""

    def __init__(self, action_name: str, current_button: int = -1):
        super().__init__(f"Button {current_button}" if current_button >= 0 else "Click to set")
        self.action_name = action_name
        self.current_button = current_button
        self.capturing = False
        self.joystick = None

        # Initialize pygame for joystick
        try:
            # Only what joysticks need: pygame.init() would also open an SDL audio device, which in
            # the AppImage mixes the host's and the bundled PulseAudio libraries and leaks ~1 GB/s
            pygame.display.init()
            pygame.joystick.init()
            if pygame.joystick.get_count() > 0:
                self.joystick = pygame.joystick.Joystick(0)
                self.joystick.init()
        except:
            pass

        self.clicked.connect(self.start_capture)

        # Timer for checking joystick input
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_joystick)

    def start_capture(self):
        """Start capturing joystick button presses"""
        if not self.joystick:
            QMessageBox.warning(self, "No Joystick", "No joystick detected. Please connect a joystick.")
            return

        self.capturing = True
        self.setText("Press a button...")
        self.setStyleSheet("background-color: #ffeb3b;")
        self.timer.start(50)  # Check every 50ms

    def check_joystick(self):
        """Check for joystick button presses"""
        if not self.capturing or not self.joystick:
            return

        pygame.event.pump()

        # Check all buttons
        for i in range(self.joystick.get_numbuttons()):
            if self.joystick.get_button(i):
                self.current_button = i
                self.setText(f"Button {i}")
                self.capturing = False
                self.setStyleSheet("")
                self.timer.stop()
                break

    def get_button(self) -> int:
        """Get the current button number"""
        return self.current_button


class DisplayConfigTab(QWidget):
    """Tab for display configuration"""

    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.vpx_manager = VPXIniManager()

        # Don't initialize ScreenResManager here - we'll create it when saving
        # with the current table_directory value to handle user changes
        self.screenres_manager = None

        self.dmd_calculator = DMDPositionCalculator()
        self.screens = self._detect_screens()
        self.init_ui()

    def _detect_screens(self):
        """Detect available screens and their properties"""
        app = QApplication.instance()
        screens = []
        for i, screen in enumerate(app.screens()):
            geometry = screen.geometry()
            screens.append({
                'index': i,
                'name': screen.name(),
                'width': geometry.width(),
                'height': geometry.height(),
                'x': geometry.x(),
                'y': geometry.y()
            })
        return screens

    def _get_smart_default_screen(self, display_type: str) -> int:
        """Get smart default screen assignment based on available screens

        Logic:
        - 1 screen: playfield only on primary (screen 0)
        - 2 screens: playfield on primary (0), backglass on secondary (1)
        - 3 screens: playfield (0), backglass (1), dmd (2)
        - 4+ screens: playfield (0), backglass (1), dmd (2), topper (3)

        fulldmd uses same screen as dmd if available
        """
        num_screens = len(self.screens)

        # Priority order for screen assignment
        display_priority = {
            'playfield': 0,      # Always screen 0 (primary)
            'backglass': 1,      # Screen 1 if available
            'dmd': 2,            # Screen 2 if available
            'fulldmd': 2,        # Same as dmd
            'topper': 3          # Screen 3 if available
        }

        default_screen = display_priority.get(display_type, 0)

        # If the default screen doesn't exist, fall back to screen 0
        if default_screen >= num_screens:
            return 0

        return default_screen

    def init_ui(self):
        layout = QVBoxLayout()

        # Scroll area for display configs
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout()

        # Create config groups for each display type
        self.display_widgets = {}

        display_types = [
            ('playfield', 'Playfield Display'),
            ('backglass', 'Backglass Display'),
            ('dmd', 'DMD Display'),
            ('fulldmd', 'Full DMD Display'),
            ('topper', 'Topper Display')
        ]

        for display_type, display_label in display_types:
            group = self.create_display_group(display_type, display_label)
            scroll_layout.addWidget(group)

        scroll_widget.setLayout(scroll_layout)
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)

        self.setLayout(layout)

    def create_display_group(self, display_type: str, label: str) -> QGroupBox:
        """Create a configuration group for a display"""
        main_group = QGroupBox(label)
        main_layout = QVBoxLayout()

        # PinballUX Configuration
        ux_group = QGroupBox("PinballUX Settings")
        ux_layout = QFormLayout()

        # Get current config
        current = getattr(self.config.displays, display_type)

        # Enabled checkbox with smart defaults
        enabled = QCheckBox()
        if current is not None:
            # Use existing config
            enabled.setChecked(current.enabled)
        else:
            # Smart defaults: only playfield is enabled by default
            enabled.setChecked(display_type == 'playfield')
        ux_layout.addRow("Enabled:", enabled)

        # Screen selection dropdown
        screen_combo = QComboBox()
        for screen in self.screens:
            screen_combo.addItem(
                f"Screen {screen['index']}: {screen['name']} ({screen['width']}x{screen['height']})",
                screen['index']
            )

        # Set current screen with smart defaults
        if current:
            # Use existing config
            for i in range(screen_combo.count()):
                if screen_combo.itemData(i) == current.screen_number:
                    screen_combo.setCurrentIndex(i)
                    break
        else:
            # Smart screen assignment based on number of available screens
            default_screen = self._get_smart_default_screen(display_type)
            for i in range(screen_combo.count()):
                if screen_combo.itemData(i) == default_screen:
                    screen_combo.setCurrentIndex(i)
                    break
        ux_layout.addRow("Screen:", screen_combo)

        # Rotation
        rotation = QComboBox()
        rotation.addItems(["0°", "90°", "180°", "270°"])
        if current:
            rotation.setCurrentIndex([0, 90, 180, 270].index(current.rotation) if current.rotation in [0, 90, 180, 270] else 0)
        else:
            rotation.setCurrentIndex(0)  # Default to 0° rotation
        ux_layout.addRow("Rotation:", rotation)

        # Window geometry (backglass/DMD/topper): fill the screen, or use the position below
        custom_geometry = None
        preview_rotation = None
        if display_type != 'playfield':
            custom_geometry = QCheckBox("Use the position/size below for the PinballUX window")
            custom_geometry.setToolTip("Lets several displays share one screen (e.g. backglass + DMD).\n"
                                       "Unchecked: the PinballUX window fills the whole screen.")
            custom_geometry.setChecked(bool(current and getattr(current, 'use_custom_geometry', False)))
            ux_layout.addRow("Window:", custom_geometry)
        else:
            preview_rotation = QComboBox()
            preview_rotation.addItems(["0°", "90°", "180°", "270°"])
            current_pr = getattr(current, 'preview_rotation', 0) if current else 0
            preview_rotation.setCurrentIndex([0, 90, 180, 270].index(current_pr) if current_pr in (0, 90, 180, 270) else 0)
            preview_rotation.setToolTip("Rotates table preview videos/images only (when Rotation is 0°),\n"
                                        "e.g. 270° for landscape media on a portrait screen rotated by the system.")
            ux_layout.addRow("Preview Rotation:", preview_rotation)

        # DMD mode (only for DMD displays)
        dmd_mode = None
        if 'dmd' in display_type:
            dmd_mode = QComboBox()
            dmd_mode.addItems(["Full Screen", "Native Size"])
            if current:
                dmd_mode.setCurrentIndex(0 if current.dmd_mode == "full" else 1)
            ux_layout.addRow("DMD Mode:", dmd_mode)

        ux_group.setLayout(ux_layout)
        main_layout.addWidget(ux_group)

        # VPinballX Configuration
        vpx_group = QGroupBox("VPinballX.ini Settings (Auto-populated from Screen)")
        vpx_layout = QFormLayout()

        # Load VPX config from VPinballX.ini
        vpx_config = self.vpx_manager.read_display_config(display_type)

        # Check if PinballUX config has manual overrides - these take precedence
        # This preserves values set by Auto-Position DMD or manual configuration
        if current:
            if current.x is not None:
                vpx_config['x'] = current.x
            if current.y is not None:
                vpx_config['y'] = current.y
            if current.width is not None:
                vpx_config['width'] = current.width
            if current.height is not None:
                vpx_config['height'] = current.height

        # Position X (auto-populated from screen, but adjustable)
        vpx_x = QSpinBox()
        vpx_x.setRange(-10000, 10000)
        vpx_x.setValue(vpx_config.get('x', 0))
        vpx_layout.addRow("X Position:", vpx_x)

        # Position Y (auto-populated from screen, but adjustable)
        vpx_y = QSpinBox()
        vpx_y.setRange(-10000, 10000)
        vpx_y.setValue(vpx_config.get('y', 0))
        vpx_layout.addRow("Y Position:", vpx_y)

        # Width (editable for DMD displays, read-only for playfield/backglass)
        vpx_width = QSpinBox()
        vpx_width.setRange(0, 10000)
        vpx_width.setValue(vpx_config.get('width', 1920))
        # Only disable for playfield and backglass (they use full screen)
        if display_type in ['playfield', 'backglass']:
            vpx_width.setEnabled(False)
        vpx_layout.addRow("Width:", vpx_width)

        # Height (editable for DMD displays, read-only for playfield/backglass)
        vpx_height = QSpinBox()
        vpx_height.setRange(0, 10000)
        vpx_height.setValue(vpx_config.get('height', 1080))
        # Only disable for playfield and backglass (they use full screen)
        if display_type in ['playfield', 'backglass']:
            vpx_height.setEnabled(False)
        vpx_layout.addRow("Height:", vpx_height)

        # VPX Rotation (for displays that support it)
        vpx_rotation = None
        if display_type in ['backglass', 'dmd', 'fulldmd', 'b2sdmd']:
            vpx_rotation = QComboBox()
            vpx_rotation.addItems(["0°", "90°", "180°", "270°"])
            vpx_rot_value = vpx_config.get('rotation', 0)
            if isinstance(vpx_rot_value, int) and vpx_rot_value in [0, 90, 180, 270]:
                vpx_rotation.setCurrentIndex([0, 90, 180, 270].index(vpx_rot_value))
            vpx_layout.addRow("VPX Rotation:", vpx_rotation)

        # Auto-Position button for DMD displays
        if 'dmd' in display_type:
            auto_pos_layout = QHBoxLayout()
            auto_pos_btn = QPushButton("🎯 Auto-Position DMD")
            auto_pos_btn.setToolTip("Automatically center DMD in lower part of screen")
            auto_pos_btn.clicked.connect(
                lambda checked=False, dt=display_type: self._auto_position_dmd(dt)
            )
            auto_pos_layout.addWidget(auto_pos_btn)
            auto_pos_layout.addStretch()
            vpx_layout.addRow("", auto_pos_layout)

        vpx_group.setLayout(vpx_layout)
        main_layout.addWidget(vpx_group)

        main_group.setLayout(main_layout)

        # Store widgets for later retrieval
        self.display_widgets[display_type] = {
            'enabled': enabled,
            'screen_combo': screen_combo,
            'rotation': rotation,
            'dmd_mode': dmd_mode,
            'custom_geometry': custom_geometry,
            'preview_rotation': preview_rotation,
            'vpx_x': vpx_x,
            'vpx_y': vpx_y,
            'vpx_width': vpx_width,
            'vpx_height': vpx_height,
            'vpx_rotation': vpx_rotation
        }

        # Connect screen selection to auto-populate VPX fields
        screen_combo.currentIndexChanged.connect(
            lambda: self._update_vpx_fields(display_type)
        )

        # Always populate width/height from selected screen (they're read-only)
        self._update_vpx_fields(display_type)

        return main_group

    def _update_vpx_fields(self, display_type: str):
        """Auto-populate VPX position/size fields based on selected screen"""
        widgets = self.display_widgets.get(display_type)
        if not widgets:
            return

        screen_idx = widgets['screen_combo'].currentData()
        if screen_idx is None:
            return

        # Find screen by matching index (not array position)
        screen = None
        for s in self.screens:
            if s['index'] == screen_idx:
                screen = s
                break

        if screen is None:
            return

        # For regular DMD and B2SDMD, don't auto-populate any values
        # These displays use manual configuration or Auto-Position button
        # Updating x/y here would overwrite auto-positioned values
        if display_type in ['dmd', 'b2sdmd']:
            return

        # Update all VPX position and size fields for other displays
        widgets['vpx_x'].setValue(screen['x'])
        widgets['vpx_y'].setValue(screen['y'])
        widgets['vpx_width'].setValue(screen['width'])
        widgets['vpx_height'].setValue(screen['height'])

    def _auto_position_dmd(self, display_type: str):
        """Automatically position DMD - full screen for fulldmd, windowed for dmd/b2sdmd"""
        widgets = self.display_widgets.get(display_type)
        if not widgets:
            return

        # Get selected screen info
        screen_idx = widgets['screen_combo'].currentData()
        if screen_idx is None:
            QMessageBox.warning(
                self,
                "No Screen Selected",
                "Please select a screen first before auto-positioning the DMD."
            )
            return

        # Find screen by matching index (not array position)
        screen = None
        for s in self.screens:
            if s['index'] == screen_idx:
                screen = s
                break

        if screen is None:
            QMessageBox.warning(
                self,
                "Screen Not Found",
                f"Screen {screen_idx} not found in detected screens."
            )
            return

        # FullDMD uses entire screen
        if display_type == 'fulldmd':
            widgets['vpx_x'].setValue(screen['x'])
            widgets['vpx_y'].setValue(screen['y'])
            widgets['vpx_width'].setValue(screen['width'])
            widgets['vpx_height'].setValue(screen['height'])

            QMessageBox.information(
                self,
                "FullDMD Auto-Positioned",
                f"FullDMD set to full screen:\n"
                f"  Position: ({screen['x']}, {screen['y']})\n"
                f"  Size: {screen['width']}x{screen['height']}\n"
                f"  Using entire screen\n\n"
                f"Click 'Save Configuration' to apply changes."
            )
            return

        # For regular DMD and B2SDMD, calculate windowed position
        dmd_type_map = {
            'dmd': 'classic',      # PinMAME DMD - classic 128x32 ratio
            'b2sdmd': 'classic',   # B2S DMD - classic ratio
        }

        dmd_aspect = dmd_type_map.get(display_type, 'classic')

        # Get cabinet configs which include optimal positioning
        cabinet_configs = self.dmd_calculator.calculate_for_cabinet_screens(
            screen['width'],
            screen['height'],
            dmd_type=dmd_aspect
        )

        # Get config for this display type
        dmd_config = cabinet_configs.get(display_type)
        if not dmd_config:
            QMessageBox.warning(
                self,
                "Calculation Error",
                f"Could not calculate position for {display_type}"
            )
            return

        # Update the widgets with calculated values
        # Add screen offset to the calculated position
        widgets['vpx_x'].setValue(screen['x'] + dmd_config.x)
        widgets['vpx_y'].setValue(screen['y'] + dmd_config.y)
        widgets['vpx_width'].setValue(dmd_config.width)
        widgets['vpx_height'].setValue(dmd_config.height)

        # Show confirmation
        QMessageBox.information(
            self,
            "DMD Auto-Positioned",
            f"DMD positioned at:\n"
            f"  Position: ({dmd_config.x}, {dmd_config.y}) on screen\n"
            f"  Size: {dmd_config.width}x{dmd_config.height}\n"
            f"  Centered horizontally in lower portion of screen\n\n"
            f"Click 'Save Configuration' to apply changes."
        )

    def save_config(self):
        """Save display configuration to both PinballUX and VPinballX.ini"""
        # Get the current table directory from VPX config (it might have been changed)
        table_dir = self.config.vpx.table_directory
        if table_dir:
            screenres_path = Path(table_dir) / "ScreenRes.txt"
            self.screenres_manager = ScreenResManager(screenres_path)
        else:
            # Fall back to default if no table directory is set
            self.screenres_manager = ScreenResManager()

        # Collect display configurations for ScreenRes.txt
        screenres_configs = {}

        for display_type, widgets in self.display_widgets.items():
            # Save PinballUX configuration
            enabled = widgets['enabled'].isChecked()
            screen_number = widgets['screen_combo'].currentData()
            rotation_idx = widgets['rotation'].currentIndex()
            rotation = [0, 90, 180, 270][rotation_idx]

            dmd_mode = "full"
            if widgets['dmd_mode']:
                dmd_mode = "full" if widgets['dmd_mode'].currentIndex() == 0 else "native"

            # Get VPX position values from widgets
            vpx_x = widgets['vpx_x'].value()
            vpx_y = widgets['vpx_y'].value()
            vpx_width = widgets['vpx_width'].value()
            vpx_height = widgets['vpx_height'].value()

            if enabled:
                monitor_config = MonitorConfig(
                    name=display_type.capitalize(),
                    screen_number=screen_number,
                    rotation=rotation,
                    enabled=enabled,
                    x=vpx_x,
                    y=vpx_y,
                    width=vpx_width,
                    height=vpx_height,
                    dmd_mode=dmd_mode,
                    use_custom_geometry=bool(widgets['custom_geometry'] and widgets['custom_geometry'].isChecked()),
                    preview_rotation=([0, 90, 180, 270][widgets['preview_rotation'].currentIndex()]
                                      if widgets['preview_rotation'] else 0),
                )
                setattr(self.config.displays, display_type, monitor_config)
            else:
                setattr(self.config.displays, display_type, None)

            # Save VPinballX.ini configuration (use same values from widgets)
            vpx_config = {
                'x': vpx_x,
                'y': vpx_y,
                'width': vpx_width,
                'height': vpx_height,
                'screen_number': screen_number
            }

            # Add rotation if supported
            if widgets['vpx_rotation']:
                vpx_rot_idx = widgets['vpx_rotation'].currentIndex()
                vpx_config['rotation'] = [0, 90, 180, 270][vpx_rot_idx]

            # Write to VPinballX.ini
            self.vpx_manager.write_display_config(display_type, vpx_config)

            # For fulldmd, also write to b2sdmd (some tables use B2S DMD instead of FlexDMD)
            if display_type == 'fulldmd':
                self.vpx_manager.write_display_config('b2sdmd', vpx_config)

            # Store for ScreenRes.txt
            screenres_configs[display_type] = vpx_config

        # Write ScreenRes.txt for B2S Server
        self.screenres_manager.write_screen_config(screenres_configs, self.screens)


VPINBALL_RELEASE = "https://github.com/vpinball/vpinball/releases/download/v10.8.0-2051-28dd6c3"


def default_vpinball_url() -> str:
    """VPinball Standalone download for this machine's architecture."""
    import platform
    if platform.machine().lower() in ("aarch64", "arm64"):
        # Official Raspberry Pi build (OpenGL ES); needs glibc 2.39+, i.e. Raspberry Pi OS Trixie
        return f"{VPINBALL_RELEASE}/VPinballX_GL-10.8.0-2052-5a81d4e-Release-linux-aarch64-rpi.zip"
    return f"{VPINBALL_RELEASE}/VPinballX_GL-10.8.0-2052-5a81d4e-Release-linux-x64.zip"


def download_ssl_context() -> ssl.SSLContext:
    """TLS settings for downloads: the system's CA certificates plus certifi's, if present.

    The AppImage's OpenSSL looks for certificates where Ubuntu keeps them (/usr/lib/ssl);
    Arch, Fedora and others don't have that folder, so the AppImage bundles certifi.
    """
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    except (ImportError, OSError):
        pass  # not bundled (.deb/source installs): system certificates only
    return context


def is_writable_dir(path: Path) -> bool:
    """Whether path is a folder we can write to, or one we could create."""
    path = Path(path)
    while not path.exists() and path != path.parent:
        path = path.parent
    return path.is_dir() and os.access(path, os.W_OK | os.X_OK)


class VPinballDownloadThread(QThread):
    """Thread for downloading and extracting VPinball"""
    progress = pyqtSignal(str)
    finished = pyqtSignal(bool, str)

    def __init__(self, url: str, dest_dir: Path):
        super().__init__()
        self.url = url
        self.dest_dir = dest_dir

    def run(self):
        work_dir = None
        try:
            # Create destination directory
            self.dest_dir.mkdir(parents=True, exist_ok=True)

            # Download and unpack in a private subfolder: the destination is chosen by the
            # user and may contain archives of their own that must not be touched
            work_dir = Path(tempfile.mkdtemp(prefix=".pinballux-download-", dir=self.dest_dir))
            zip_path = work_dir / "vpinball.zip"
            self.progress.emit("Downloading VPinball...")
            self._download(zip_path)
            self.progress.emit("Download complete!")

            # Extract zip
            self.progress.emit("Extracting zip file...")
            unpacked = work_dir / "unpacked"
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(unpacked)

                # The release zip normally holds a single tar file with the actual program
                tar_files = [p for pattern in ("*.tar", "*.tar.gz", "*.tar.bz2", "*.tar.xz", "*.tgz")
                             for p in sorted(unpacked.glob(pattern))]
                if tar_files:
                    self.progress.emit(f"Extracting {tar_files[0].name} to {self.dest_dir}...")
                    with tarfile.open(tar_files[0], 'r:*') as tar_ref:
                        tar_ref.extractall(self.dest_dir)
                else:
                    self.progress.emit(f"Extracting to {self.dest_dir}...")
                    zip_ref.extractall(self.dest_dir)

            self.finished.emit(True, f"✓ VPinball installed successfully to {self.dest_dir}")

        except Exception as e:
            self.finished.emit(False, f"Error: {str(e)}")
        finally:
            if work_dir is not None:
                shutil.rmtree(work_dir, ignore_errors=True)

    def _download(self, target: Path):
        """Download self.url to target, reporting each percent once."""
        with urllib.request.urlopen(self.url, context=download_ssl_context(), timeout=60) as response, \
                open(target, 'wb') as out:
            total = int(response.headers.get('Content-Length') or 0)
            done = 0
            last_percent = -1
            while chunk := response.read(256 * 1024):
                out.write(chunk)
                done += len(chunk)
                percent = done * 100 // total if total else -1
                if percent != last_percent:
                    last_percent = percent
                    self.progress.emit(f"Downloading: {percent}%")
        if total and done != total:
            raise OSError(f"Download incomplete ({done} of {total} bytes), please try again")


class VPXConfigTab(QWidget):
    """Tab for VPX configuration"""

    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.vpx_manager = VPXIniManager()
        self.download_thread = None
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # VPX Mode (Desktop vs Cabinet)
        mode_group = QGroupBox("VPinball Mode")
        mode_layout = QVBoxLayout()

        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Desktop View (BGSet=0)", 0)
        self.mode_combo.addItem("Cabinet Mode (BGSet=1)", 1)

        # Read current BGSet value from VPinballX.ini
        current_bgset = self.vpx_manager.read_bgset()
        self.mode_combo.setCurrentIndex(current_bgset)

        mode_layout.addWidget(QLabel("Display Mode:"))
        mode_layout.addWidget(self.mode_combo)

        mode_info = QLabel(
            "• Desktop View: Single playfield display only\n"
            "• Cabinet Mode: Multi-screen pinball cabinet setup"
        )
        mode_info.setStyleSheet("color: #666; font-size: 11px;")
        mode_layout.addWidget(mode_info)

        mode_group.setLayout(mode_layout)
        layout.addWidget(mode_group)

        # VPX Executable
        exe_group = QGroupBox("Visual Pinball Executable")
        exe_layout = QHBoxLayout()
        self.exe_path = QLineEdit(self.config.vpx.executable_path)
        exe_layout.addWidget(self.exe_path)
        browse_exe = QPushButton("Browse...")
        browse_exe.clicked.connect(self.browse_executable)
        exe_layout.addWidget(browse_exe)
        exe_group.setLayout(exe_layout)
        layout.addWidget(exe_group)

        # Table Directory
        table_group = QGroupBox("Table Directory")
        table_layout = QHBoxLayout()
        self.table_dir = QLineEdit(self.config.vpx.table_directory)
        table_layout.addWidget(self.table_dir)
        browse_table = QPushButton("Browse...")
        browse_table.clicked.connect(self.browse_table_dir)
        table_layout.addWidget(browse_table)
        table_group.setLayout(table_layout)
        layout.addWidget(table_group)

        # Media Directory
        media_group = QGroupBox("Media Directory")
        media_layout = QHBoxLayout()
        self.media_dir = QLineEdit(self.config.vpx.media_directory)
        media_layout.addWidget(self.media_dir)
        browse_media = QPushButton("Browse...")
        browse_media.clicked.connect(self.browse_media_dir)
        media_layout.addWidget(browse_media)
        media_group.setLayout(media_layout)
        layout.addWidget(media_group)

        # VPinball Download
        download_group = QGroupBox("Download VPinball")
        download_layout = QVBoxLayout()

        # URL field
        url_layout = QHBoxLayout()
        url_layout.addWidget(QLabel("Download URL:"))
        self.vpinball_url = QLineEdit(default_vpinball_url())
        url_layout.addWidget(self.vpinball_url)
        download_layout.addLayout(url_layout)

        # Install folder
        install_layout = QHBoxLayout()
        install_layout.addWidget(QLabel("Install to:"))
        self.install_dir = QLineEdit(str(self._default_install_dir()))
        self.install_dir.setToolTip("Folder VPinball is downloaded and extracted into")
        install_layout.addWidget(self.install_dir)
        browse_install = QPushButton("Browse...")
        browse_install.clicked.connect(self.browse_install_dir)
        install_layout.addWidget(browse_install)
        download_layout.addLayout(install_layout)

        # Download button
        button_layout = QHBoxLayout()
        self.download_btn = QPushButton("Download and Install")
        self.download_btn.clicked.connect(self.download_vpinball)
        button_layout.addWidget(self.download_btn)
        button_layout.addStretch()
        download_layout.addLayout(button_layout)

        # Progress log
        self.download_log = QTextEdit()
        self.download_log.setMaximumHeight(100)
        self.download_log.setReadOnly(True)
        download_layout.addWidget(self.download_log)

        download_group.setLayout(download_layout)
        layout.addWidget(download_group)

        layout.addStretch()
        self.setLayout(layout)

    def browse_executable(self):
        """Browse for VPX executable"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Visual Pinball Executable",
            str(Path(self.exe_path.text()).parent) if self.exe_path.text() else "",
            "Executable Files (*)"
        )
        if file_path:
            self.exe_path.setText(file_path)

    def browse_table_dir(self):
        """Browse for table directory"""
        dir_path = QFileDialog.getExistingDirectory(
            self,
            "Select Table Directory",
            self.table_dir.text() or ""
        )
        if dir_path:
            self.table_dir.setText(dir_path)

    def browse_media_dir(self):
        """Browse for media directory"""
        dir_path = QFileDialog.getExistingDirectory(
            self,
            "Select Media Directory",
            self.media_dir.text() or ""
        )
        if dir_path:
            self.media_dir.setText(dir_path)

    def browse_install_dir(self):
        """Browse for the folder VPinball is installed into"""
        start = Path(self.install_dir.text()).expanduser()
        while not start.is_dir() and start != start.parent:
            start = start.parent
        dir_path = QFileDialog.getExistingDirectory(self, "Select VPinball Install Folder", str(start))
        if not dir_path:
            return
        folder = Path(dir_path)
        # VPinball is many files: give it its own subfolder unless the chosen folder is
        # empty or already holds a VPinball install
        try:
            if any(folder.iterdir()) and not (folder / "VPinballX_GL").exists():
                folder = folder / "vpinball"
        except OSError:
            pass
        self.install_dir.setText(str(folder))

    def _default_install_dir(self) -> Path:
        """Suggested VPinball install folder, always one the user can write to.

        When frozen (AppImage), __file__ resolves inside the read-only mount, so the
        configured executable's folder is used instead of the project folder. Both can be
        under /opt/pinballux (the .deb layout and default config), which normal users
        can't write to; then fall back to ~/.local/opt/vpinball.
        """
        is_frozen = (getattr(sys, 'frozen', False)
                     or hasattr(sys, '_MEIPASS')
                     or os.environ.get('APPIMAGE'))
        if is_frozen or platform_support.is_raspberry_pi():
            # Raspberry Pi installs (raspberry-pi/install.sh) keep VPinball in
            # ~/.local/opt/vpinball, outside the git checkout
            exe_cfg = self.config.vpx.executable_path
            preferred = Path(exe_cfg).expanduser().parent if exe_cfg else None
        else:
            preferred = Path(project_root) / "vpinball"
        if preferred and preferred.is_absolute() and is_writable_dir(preferred):
            return preferred
        return Path.home() / ".local" / "opt" / "vpinball"

    def download_vpinball(self):
        """Download and install VPinball"""
        url = self.vpinball_url.text().strip()
        if not url:
            QMessageBox.warning(self, "Error", "Please enter a download URL")
            return

        # Destination directory
        install_dir = self.install_dir.text().strip()
        dest_dir = Path(install_dir).expanduser()
        if not install_dir or not dest_dir.is_absolute():
            QMessageBox.warning(self, "Error", "Please enter the full path of the folder to install VPinball to")
            return
        if not is_writable_dir(dest_dir):
            QMessageBox.warning(self, "Error", f"You don't have permission to write to:\n{dest_dir}\n\n"
                                               "Please choose another folder.")
            return

        # Confirm download
        reply = QMessageBox.question(
            self,
            "Download VPinball",
            f"This will download and install VPinball to:\n{dest_dir}\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        # Start download
        self.download_log.clear()
        self.download_log.append("Starting download...")
        self.download_btn.setEnabled(False)

        self.download_thread = VPinballDownloadThread(url, dest_dir)
        self.download_thread.progress.connect(self.on_download_progress)
        self.download_thread.finished.connect(self.on_download_finished)
        self.download_thread.start()

    def on_download_progress(self, message: str):
        """Handle download progress"""
        self.download_log.append(message)

    def on_download_finished(self, success: bool, message: str):
        """Handle download completion"""
        self.download_btn.setEnabled(True)
        self.download_log.append(message)

        if success:
            # Update executable path to the downloaded binary
            exe_path = self.download_thread.dest_dir / "VPinballX_GL"
            if exe_path.exists():
                self.exe_path.setText(str(exe_path))
                self.download_log.append(f"Executable path updated to: {exe_path}")

                # Execute VPinballX_GL to create initial VPinballX.ini
                self.download_log.append("Creating initial VPinballX.ini configuration...")
                try:
                    import subprocess
                    # Run VPinballX_GL with no arguments to initialize config
                    # It should exit quickly and create the default ini file
                    result = subprocess.run(
                        [str(exe_path)],
                        timeout=5,
                        capture_output=True,
                        text=True,
                        env=clean_child_environment()
                    )

                    # Check if VPinballX.ini was created
                    vpx_ini_path = Path.home() / ".vpinball" / "VPinballX.ini"
                    if vpx_ini_path.exists():
                        self.download_log.append(f"✓ VPinballX.ini created at: {vpx_ini_path}")
                    else:
                        self.download_log.append("⚠ VPinballX.ini not found - you may need to run VPinball manually once")

                except subprocess.TimeoutExpired:
                    # This is expected - VPinball might open a window that needs to be closed
                    self.download_log.append("VPinball launched (you may need to close it)")
                    vpx_ini_path = Path.home() / ".vpinball" / "VPinballX.ini"
                    if vpx_ini_path.exists():
                        self.download_log.append(f"✓ VPinballX.ini created at: {vpx_ini_path}")
                except Exception as e:
                    self.download_log.append(f"Note: Could not auto-launch VPinball: {e}")
                    self.download_log.append("Please run VPinball once manually to create VPinballX.ini")

                message += "\n\nClick 'Save Configuration' to keep using it."

            QMessageBox.information(self, "Success", message)
        else:
            QMessageBox.critical(self, "Error", message)

    def save_config(self):
        """Save VPX configuration"""
        self.config.vpx.executable_path = self.exe_path.text()
        self.config.vpx.table_directory = self.table_dir.text()
        self.config.vpx.media_directory = self.media_dir.text()

        # Save BGSet value to VPinballX.ini
        bgset = self.mode_combo.currentData()
        self.vpx_manager.write_bgset(bgset)


class KeyboardConfigTab(QWidget):
    """Tab for keyboard configuration"""

    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        form = QFormLayout()

        # Create key capture buttons
        self.key_buttons = {}

        key_actions = [
            ('exit_key', 'Exit Application'),
            ('select_key', 'Select/Launch Table'),
            ('left_key', 'Navigate Left'),
            ('right_key', 'Navigate Right'),
        ]

        for key_attr, label in key_actions:
            current_key = getattr(self.config.input, key_attr, "")
            button = KeyCaptureButton(current_key)
            self.key_buttons[key_attr] = button
            form.addRow(f"{label}:", button)

        layout.addLayout(form)
        layout.addStretch()
        self.setLayout(layout)

    def save_config(self):
        """Save keyboard configuration"""
        for key_attr, button in self.key_buttons.items():
            setattr(self.config.input, key_attr, button.current_key)


class JoystickConfigTab(QWidget):
    """Tab for joystick configuration"""

    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.vpx_manager = VPXIniManager()
        self.gc_manager = GameControllerManager()
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        # Joystick info
        info_label = QLabel()
        try:
            pygame.display.init()  # not pygame.init(), see JoystickButton
            pygame.joystick.init()

            if pygame.joystick.get_count() > 0:
                joy = pygame.joystick.Joystick(0)
                joy.init()
                info_label.setText(f"Joystick detected: {joy.get_name()}\nButtons: {joy.get_numbuttons()}")
            else:
                info_label.setText("No joystick detected")
        except:
            info_label.setText("Error initializing joystick")

        layout.addWidget(info_label)

        # Enable checkbox
        self.enabled = QCheckBox("Enable Joystick Input")
        self.enabled.setChecked(self.config.input.joystick_enabled)
        layout.addWidget(self.enabled)

        # Raw encoder buttons: read back from this joystick's gamecontrollerdb.txt mapping
        # (VPinballX.ini holds game-controller button numbers, not raw ones), then fall back
        # to the PinballUX config
        try:
            vpx_buttons = self.gc_manager.read_raw_buttons()
        except Exception:
            vpx_buttons = {}

        # Button mappings
        form = QFormLayout()

        self.button_widgets = {}

        button_actions = [
            ('WHEEL_LEFT', 'Navigate Left'),
            ('WHEEL_RIGHT', 'Navigate Right'),
            ('SELECT', 'Select/Launch Table'),
            ('LEFT_FLIPPER', 'Left Flipper'),
            ('RIGHT_FLIPPER', 'Right Flipper'),
            ('PLUNGER', 'Plunger'),
            ('START', 'Start Game'),
            ('MENU', 'Menu/Add Credit'),
            ('LEFT_MAGNASAVE', 'Left MagnaSave'),
            ('RIGHT_MAGNASAVE', 'Right MagnaSave'),
            ('EXIT_TABLE', 'Exit Table'),
        ]

        for action, label in button_actions:
            # Use VPX config if available, otherwise fall back to PinballUX config
            if action in vpx_buttons:
                current_button = vpx_buttons[action]
            else:
                current_button = self.config.input.joystick_buttons.get(action, -1)

            button = JoystickButton(action, current_button)
            self.button_widgets[action] = button
            form.addRow(f"{label}:", button)

        layout.addLayout(form)
        layout.addStretch()
        self.setLayout(layout)

    def save_config(self):
        """Save joystick configuration"""
        self.config.input.joystick_enabled = self.enabled.isChecked()

        for action, button in self.button_widgets.items():
            btn_num = button.get_button()
            if btn_num >= 0:
                self.config.input.joystick_buttons[action] = btn_num

        # Save to VPinballX.ini
        self._save_to_vpx_ini()

        # Save to gamecontroller database for SDL/VPinball
        self._save_to_gamecontroller_db()

    def _save_to_vpx_ini(self):
        """Save joystick button mappings to VPinballX.ini"""
        vpx_path = Path.home() / ".vpinball" / "VPinballX.ini"

        if not vpx_path.exists():
            return  # VPX config doesn't exist yet

        # VPinball Standalone reads Joy* as SDL game-controller button + 1 (the device is opened
        # through gamecontrollerdb.txt), so translate the raw encoder buttons. Unassigned -> 0.
        vpx_mappings = GameControllerManager.vpx_joy_values(self.config.input.joystick_buttons)

        if not vpx_mappings:
            return  # Nothing to save

        try:
            # Create backup
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = vpx_path.parent / f"VPinballX.ini.backup_{timestamp}"
            shutil.copy2(vpx_path, backup_path)

            # Read the file
            with open(vpx_path, 'r') as f:
                lines = f.readlines()

            # Track which keys we've updated
            updated_keys = set()

            # Update existing joystick button lines
            for i, line in enumerate(lines):
                line_lower = line.lower().strip()
                for key, value in vpx_mappings.items():
                    key_lower = key.lower()
                    if line_lower.startswith(f"{key_lower} =") or line_lower.startswith(f"{key_lower}="):
                        original_key = line.split('=')[0].strip()
                        lines[i] = f"{original_key} = {value}\n"
                        updated_keys.add(key.lower())
                        break

            # Add any missing keys at the end of [Player] section
            missing_keys = set(k.lower() for k in vpx_mappings.keys()) - updated_keys
            if missing_keys:
                # Find the [Player] section
                player_section_idx = None
                next_section_idx = None

                for i, line in enumerate(lines):
                    if line.strip().lower() == '[player]':
                        player_section_idx = i
                    elif player_section_idx is not None and line.strip().startswith('['):
                        next_section_idx = i
                        break

                # Insert missing keys before the next section
                if player_section_idx is not None:
                    insert_idx = next_section_idx if next_section_idx else len(lines)
                    for key, value in vpx_mappings.items():
                        if key.lower() in missing_keys:
                            lines.insert(insert_idx, f"{key} = {value}\n")

            # Write back
            with open(vpx_path, 'w') as f:
                f.writelines(lines)

        except Exception as e:
            # Silently fail - VPX config is optional
            pass

    def _save_to_gamecontroller_db(self):
        """Save joystick mappings to SDL gamecontroller database"""
        try:
            # Generate mapping from actual button configuration
            success = self.gc_manager.update_from_button_mappings(self.config.input.joystick_buttons)

            if success:
                print(f"✓ VPinball-compatible gamecontroller mapping saved")
                return True
            else:
                print("⚠ Could not save gamecontroller mapping (no joystick detected?)")
                return False

        except Exception as e:
            # Don't fail the entire save if this doesn't work
            print(f"Warning: Could not update gamecontroller database: {e}")
            import traceback
            traceback.print_exc()
            return False


class AudioConfigTab(QWidget):
    """Tab for audio configuration"""

    def __init__(self, config: Config):
        super().__init__()
        self.config = config
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        self.table_audio = QCheckBox("Play table audio when navigating")
        self.table_audio.setChecked(self.config.audio.table_audio)
        layout.addWidget(self.table_audio)

        layout.addStretch()
        self.setLayout(layout)

    def save_config(self):
        """Save audio configuration"""
        self.config.audio.table_audio = self.table_audio.isChecked()


class SetupWindow(QMainWindow):
    """Main setup window"""

    def __init__(self):
        super().__init__()
        self.config = Config()
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("PinballUX Setup")
        self.setMinimumSize(800, 600)

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # Tab widget
        tabs = QTabWidget()

        # Create tabs
        self.display_tab = DisplayConfigTab(self.config)
        self.vpx_tab = VPXConfigTab(self.config)
        self.keyboard_tab = KeyboardConfigTab(self.config)
        self.joystick_tab = JoystickConfigTab(self.config)
        self.audio_tab = AudioConfigTab(self.config)

        tabs.addTab(self.vpx_tab, "Visual Pinball")
        tabs.addTab(self.display_tab, "Displays")
        tabs.addTab(self.keyboard_tab, "Keyboard")
        tabs.addTab(self.joystick_tab, "Joystick")
        tabs.addTab(self.audio_tab, "Audio")

        layout.addWidget(tabs)

        # Buttons
        button_layout = QHBoxLayout()

        reset_btn = QPushButton("Reset All to Defaults")
        reset_btn.clicked.connect(self.reset_to_defaults)
        reset_btn.setStyleSheet("color: #ff6666; font-size: 13px; padding: 8px;")
        button_layout.addWidget(reset_btn)

        button_layout.addStretch()

        save_btn = QPushButton("Save Configuration")
        save_btn.clicked.connect(self.save_config)
        save_btn.setStyleSheet("font-weight: bold; font-size: 14px; padding: 10px;")
        button_layout.addWidget(save_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.close)
        button_layout.addWidget(cancel_btn)

        layout.addLayout(button_layout)

    def reset_to_defaults(self):
        """Delete all config and credentials, reload with defaults."""
        reply = QMessageBox.warning(
            self,
            "Reset All Configuration",
            "This will delete all saved configuration and FTP credentials and reset everything to defaults.\n\nAre you sure?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        config_dir = Path.home() / ".config" / "pinballux"
        for filename in ("config.json", "ftp_credentials.json"):
            path = config_dir / filename
            if path.exists():
                path.unlink()

        # Reload with fresh defaults
        self.config = Config()
        self.display_tab.config = self.config
        self.vpx_tab.config = self.config
        self.keyboard_tab.config = self.config
        self.joystick_tab.config = self.config
        self.audio_tab.config = self.config

        self.display_tab.init_ui()
        self.vpx_tab.init_ui()
        self.keyboard_tab.init_ui()
        self.joystick_tab.init_ui()
        self.audio_tab.init_ui()

        QMessageBox.information(self, "Reset Complete", "Configuration reset to defaults.\nFTP credentials have also been cleared.")

    def save_config(self):
        """Save all configuration"""
        try:
            # Save VPX tab first so table/media directories are updated
            # before other tabs that depend on them (like display tab)
            self.vpx_tab.save_config()
            self.display_tab.save_config()
            self.keyboard_tab.save_config()
            self.joystick_tab.save_config()
            self.audio_tab.save_config()

            # Write to file
            self.config.save()

            # Check if VPX config exists
            vpx_path = Path.home() / ".vpinball" / "VPinballX.ini"
            vpx_msg = ""
            if vpx_path.exists():
                vpx_msg = f"\n\nVPinballX.ini updated:\n{vpx_path}\n(Display positions, joystick mappings)"

            # Check if ScreenRes.txt was updated
            screenres_path = Path.home() / ".vpinball" / "data" / "tables" / "ScreenRes.txt"
            screenres_msg = ""
            if screenres_path.exists():
                screenres_msg = f"\n\nScreenRes.txt updated:\n{screenres_path}\n(B2S Server display configuration)"

            # Check if gamecontroller db was updated
            gc_path = Path.home() / ".vpinball" / "gamecontrollerdb.txt"
            gc_msg = ""
            if gc_path.exists():
                gc_msg = f"\n\ngamecontrollerdb.txt updated:\n{gc_path}\n(Joystick GUID and SDL mappings)"

            QMessageBox.information(
                self,
                "Success",
                f"Configuration saved successfully!\n\nPinballUX config:\n{self.config.config_file}{vpx_msg}{screenres_msg}{gc_msg}"
            )

        except Exception as e:
            QMessageBox.critical(
                self,
                "Error",
                f"Error saving configuration:\n{e}"
            )


def main():
    platform_support.apply_qt_environment()
    app = QApplication(sys.argv)
    window = SetupWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
