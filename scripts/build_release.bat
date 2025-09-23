@echo off
REM Build release packages locally (Windows)
REM Usage: scripts\build_release.bat [version]

set VERSION=%1
if "%VERSION%"=="" set VERSION=1.0.0

set BUILD_DIR=build
set RELEASE_DIR=release

echo Building Blender Krita Layer Transfer v%VERSION%

REM Clean previous builds
if exist %BUILD_DIR% rmdir /s /q %BUILD_DIR%
if exist %RELEASE_DIR% rmdir /s /q %RELEASE_DIR%
mkdir %BUILD_DIR%
mkdir %RELEASE_DIR%

REM Build Blender addon
echo Building Blender addon...
cd Blender
powershell -command "Compress-Archive -Path * -DestinationPath ..\%RELEASE_DIR%\blender_krita_layer_transfer_blender_v%VERSION%.zip -Force"
cd ..
echo Blender addon built

REM Build Krita plugin
echo Building Krita plugin...
mkdir %BUILD_DIR%\pykrita
xcopy /E /I Krita\BlenderKritaLayerTransfer %BUILD_DIR%\pykrita\BlenderKritaLayerTransfer
copy Krita\BlenderKritaLayerTransfer.desktop %BUILD_DIR%\pykrita\
if exist Krita\Manual.html copy Krita\Manual.html %BUILD_DIR%\pykrita\BlenderKritaLayerTransfer\
cd %BUILD_DIR%
powershell -command "Compress-Archive -Path pykrita\* -DestinationPath ..\%RELEASE_DIR%\blender_krita_layer_transfer_krita_v%VERSION%.zip -Force"
cd ..
echo Krita plugin built

REM Build complete package
echo Building complete package...
mkdir %BUILD_DIR%\complete
xcopy /E /I Blender %BUILD_DIR%\complete\Blender
xcopy /E /I Krita %BUILD_DIR%\complete\Krita
copy README.md %BUILD_DIR%\complete\
copy LICENSE %BUILD_DIR%\complete\
cd %BUILD_DIR%\complete
powershell -command "Compress-Archive -Path * -DestinationPath ..\..\%RELEASE_DIR%\blender_krita_layer_transfer_complete_v%VERSION%.zip -Force"
cd ..\..
echo Complete package built

REM Clean build directory
rmdir /s /q %BUILD_DIR%

echo.
echo Release packages created in %RELEASE_DIR%:
dir %RELEASE_DIR%
echo.
echo Done!