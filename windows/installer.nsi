Unicode true
Target amd64-unicode
RequestExecutionLevel user
Name "Pulse"
OutFile "Pulse-Setup-x64.exe"
Icon "windows/Pulse.ico"
UninstallIcon "windows/Pulse.ico"
InstallDir "$LOCALAPPDATA\Programs\PulseMonitor"
SetCompressor /SOLID lzma
!include "MUI2.nsh"
!define MUI_ABORTWARNING
!define MUI_ICON "windows/Pulse.ico"
!define MUI_UNICON "windows/Pulse.ico"
!define MUI_WELCOMEPAGE_TITLE "Set up Pulse"
!define MUI_WELCOMEPAGE_TEXT "Monitor this PC from your phone.$\r$\n$\r$\nPulse installs for your Windows account. You can choose whether to start it at sign-in from the tray menu.$\r$\n$\r$\nFor private mobile access, sign into Tailscale on both devices. If Pulse is running, quit it from the tray first."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchPulse
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function LaunchPulse
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\runtime\pythonw.exe" "$INSTDIR\tray.py"'
FunctionEnd
Section
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "${STAGE}/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$SMPROGRAMS\Pulse.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\tray.py"' "$INSTDIR\Pulse.ico"
  CreateShortCut "$DESKTOP\Pulse.lnk" "$INSTDIR\runtime\pythonw.exe" '"$INSTDIR\tray.py"' "$INSTDIR\Pulse.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PulseMonitor" "DisplayName" "Pulse PC Monitor"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PulseMonitor" "DisplayVersion" "0.2.0"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PulseMonitor" "DisplayIcon" "$INSTDIR\Pulse.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PulseMonitor" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "PulseMonitor"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PulseMonitor"
  Delete "$DESKTOP\Pulse.lnk"
  Delete "$SMPROGRAMS\Pulse.lnk"
  Delete "$LOCALAPPDATA\PulseMonitor\device.key"
  Delete "$LOCALAPPDATA\PulseMonitor\pulse.log"
  RMDir "$LOCALAPPDATA\PulseMonitor"
  !include "${FILES}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
