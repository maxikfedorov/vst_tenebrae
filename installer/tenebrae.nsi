; ===========================================================================
;  TENEBRAE by FEDOROV — Windows x64 installer (NSIS Modern UI 2)
; ---------------------------------------------------------------------------
;  Installs:
;    * Tenebrae.vst3  ->  %PROGRAMFILES%\Common Files\VST3\Tenebrae.vst3
;    * Tenebrae.exe   ->  %PROGRAMFILES%\FEDOROV\Tenebrae\Tenebrae.exe
;    * Start Menu shortcut, Uninstall.exe, Add/Remove Programs entry.
;
;  Release build (from the repository root):
;    makensis installer/tenebrae.nsi
; ===========================================================================

Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
BrandingText "TENEBRAE by FEDOROV"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"

; ---------------------------------------------------------------------------
;  Product defines
; ---------------------------------------------------------------------------
!ifndef VERSION
  !define VERSION "1.0.0"
!endif

!ifndef PRODUCT_NAME
  !define PRODUCT_NAME "TENEBRAE"
!endif

!ifndef PUBLISHER
  !define PUBLISHER "FEDOROV"
!endif

!ifndef PRODUCT_URL
  !define PRODUCT_URL "https://github.com/maxikfedorov/vst_tenebrae"
!endif

!ifndef SRC_VST3
  !define SRC_VST3 "../build_win/Tenebrae_artefacts/Release/VST3/Tenebrae.vst3"
!endif

!ifndef SRC_EXE
  !define SRC_EXE "../build_win/Tenebrae_artefacts/Release/Standalone/Tenebrae.exe"
!endif

!ifndef OUTFILE
  !define OUTFILE "../dist/Tenebrae_v${VERSION}_Windows_x64_Setup.exe"
!endif

!define REG_UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\Tenebrae"
!define REG_APP       "Software\${PUBLISHER}\Tenebrae"
!define VST3_DIR      "$PROGRAMFILES64\Common Files\VST3\Tenebrae.vst3"

Name "${PRODUCT_NAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$PROGRAMFILES64\FEDOROV\Tenebrae"
InstallDirRegKey HKLM "${REG_APP}" "InstallDir"
RequestExecutionLevel admin
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1033 "ProductName"     "${PRODUCT_NAME}"
VIAddVersionKey /LANG=1033 "ProductVersion"  "${VERSION}"
VIAddVersionKey /LANG=1033 "CompanyName"     "${PUBLISHER}"
VIAddVersionKey /LANG=1033 "FileDescription" "${PRODUCT_NAME} installer"
VIAddVersionKey /LANG=1033 "FileVersion"     "${VERSION}"
VIAddVersionKey /LANG=1033 "LegalCopyright"  "GNU GPLv3 · Maxim Fedorov"

; ---------------------------------------------------------------------------
;  Modern UI 2 appearance
; ---------------------------------------------------------------------------
!define MUI_ICON                          "assets/tenebrae.ico"
!define MUI_UNICON                        "assets/tenebrae.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEFINISHPAGE_BITMAP      "assets/nsis_wizard.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP    "assets/nsis_wizard.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP            "assets/nsis_header.bmp"
!define MUI_HEADERIMAGE_UNBITMAP          "assets/nsis_header.bmp"

!define MUI_WELCOMEPAGE_TITLE    "Install ${PRODUCT_NAME}"
!define MUI_WELCOMEPAGE_TEXT     "This wizard installs ${PRODUCT_NAME} ${VERSION} for Windows x64.$\r$\n$\r$\nThe VST3 plug-in goes into the shared VST3 folder so every DAW can see it. The Standalone application and Start Menu shortcut are optional.$\r$\n$\r$\n${PRODUCT_NAME} is free software under the GNU GPLv3."
!define MUI_FINISHPAGE_TITLE     "${PRODUCT_NAME} is installed"
!define MUI_FINISHPAGE_TEXT      "The VST3 plug-in is available in your DAW after a plugin rescan.$\r$\n$\r$\nInsert TENEBRAE on the DI track BEFORE the high-gain amp sim or cab IR."
!define MUI_FINISHPAGE_LINK      "Project repository and release notes"
!define MUI_FINISHPAGE_LINK_LOCATION "${PRODUCT_URL}"
!define MUI_FINISHPAGE_RUN       "$INSTDIR\${PRODUCT_NAME}.exe"
!define MUI_FINISHPAGE_RUN_TEXT  "Launch ${PRODUCT_NAME} Standalone"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "../LICENSE"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"

; ---------------------------------------------------------------------------
;  Initialisation
; ---------------------------------------------------------------------------
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP|MB_OK "${PRODUCT_NAME} requires 64-bit Windows."
    Abort
  ${EndIf}
  SetRegView 64
  ${If} ${FileExists} "$INSTDIR\Uninstall.exe"
    MessageBox MB_ICONQUESTION|MB_YESNO \
      "${PRODUCT_NAME} appears to be installed in $INSTDIR.$\r$\nContinue and overwrite it?" \
      IDYES +2
    Abort
  ${EndIf}
FunctionEnd

Function un.onInit
  SetRegView 64
FunctionEnd

; ---------------------------------------------------------------------------
;  Sections
; ---------------------------------------------------------------------------
Section "VST3 plug-in (required)" SEC_VST3
  SectionIn RO
  DetailPrint "Removing previous VST3 bundle (if any)..."
  RMDir /r "${VST3_DIR}"
  DetailPrint "Installing VST3 bundle..."
  SetOutPath "${VST3_DIR}"
  File /r "${SRC_VST3}\*.*"
SectionEnd

Section "Standalone application" SEC_STANDALONE
  DetailPrint "Installing Standalone application..."
  SetOutPath "$INSTDIR"
  File "${SRC_EXE}"
  File "../LICENSE"
  FileOpen $0 "$INSTDIR\README.txt" w
  FileWrite $0 "${PRODUCT_NAME} ${VERSION} by ${PUBLISHER}$\r$\n"
  FileWrite $0 "Pre-Amp DI Sculptor & Synth Fuzz for 5150, Diezel, Marshall and JCM800 rigs.$\r$\n"
  FileWrite $0 "Licensed under the GNU General Public License v3.0.$\r$\n"
  FileWrite $0 "Source: ${PRODUCT_URL}$\r$\n"
  FileClose $0
SectionEnd

Section "Start Menu shortcut" SEC_SHORTCUT
  CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
  CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk" \
    "$INSTDIR\${PRODUCT_NAME}.exe" "" "$INSTDIR\${PRODUCT_NAME}.exe" 0
  CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall ${PRODUCT_NAME}.lnk" \
    "$INSTDIR\Uninstall.exe" "" "$INSTDIR\Uninstall.exe" 0
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_VST3} "The VST3 plug-in installed into $PROGRAMFILES64\Common Files\VST3\Tenebrae.vst3."
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_STANDALONE} "A standalone application for rehearsing without a DAW."
  !insertmacro MUI_DESCRIPTION_TEXT ${SEC_SHORTCUT} "Start Menu shortcuts for the Standalone app and the uninstaller."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; ---------------------------------------------------------------------------
;  Post-install bookkeeping
; ---------------------------------------------------------------------------
Section -Post
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  ${GetSize} "$INSTDIR" "/S=1" $0 $1 $2

  WriteRegStr HKLM "${REG_APP}" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "${REG_APP}" "Version"    "${VERSION}"

  WriteRegStr HKLM "${REG_UNINSTALL}" "DisplayName"     "${PRODUCT_NAME} by ${PUBLISHER}"
  WriteRegStr HKLM "${REG_UNINSTALL}" "DisplayVersion"  "${VERSION}"
  WriteRegStr HKLM "${REG_UNINSTALL}" "Publisher"       "Maxim Fedorov (${PUBLISHER} Audio)"
  WriteRegStr HKLM "${REG_UNINSTALL}" "URLInfoAbout"    "${PRODUCT_URL}"
  WriteRegStr HKLM "${REG_UNINSTALL}" "DisplayIcon"     "$INSTDIR\Uninstall.exe"
  WriteRegStr HKLM "${REG_UNINSTALL}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${REG_UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${REG_UNINSTALL}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${REG_UNINSTALL}" "EstimatedSize" $0
  WriteRegDWORD HKLM "${REG_UNINSTALL}" "NoModify" 1
  WriteRegDWORD HKLM "${REG_UNINSTALL}" "NoRepair" 1

  WriteRegStr HKLM "Software\Microsoft\Windows\CurrentVersion\App Paths\${PRODUCT_NAME}.exe" "" "$INSTDIR\${PRODUCT_NAME}.exe"
SectionEnd

; ---------------------------------------------------------------------------
;  Uninstaller
; ---------------------------------------------------------------------------
Section "Uninstall"
  DetailPrint "Removing VST3 bundle..."
  RMDir /r "${VST3_DIR}"

  DetailPrint "Removing application files..."
  Delete "$INSTDIR\${PRODUCT_NAME}.exe"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\Uninstall.exe"

  DetailPrint "Removing shortcuts..."
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk"
  Delete "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall ${PRODUCT_NAME}.lnk"
  RMDir "$SMPROGRAMS\${PRODUCT_NAME}"

  DeleteRegKey HKLM "${REG_UNINSTALL}"
  DeleteRegKey HKLM "${REG_APP}"
  DeleteRegKey HKLM "Software\Microsoft\Windows\CurrentVersion\App Paths\${PRODUCT_NAME}.exe"

  RMDir "$INSTDIR"
SectionEnd
