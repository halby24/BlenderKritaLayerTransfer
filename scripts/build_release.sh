#!/bin/bash

# Build release packages locally
# Usage: ./scripts/build_release.sh [version]

VERSION=${1:-1.0.0}
BUILD_DIR="build"
RELEASE_DIR="release"

echo "Building Blender Krita Layer Transfer v$VERSION"

# Clean previous builds
rm -rf $BUILD_DIR $RELEASE_DIR
mkdir -p $BUILD_DIR $RELEASE_DIR

# Build Blender addon
echo "Building Blender addon..."
cd Blender
zip -r ../$RELEASE_DIR/blender_krita_layer_transfer_blender_v${VERSION}.zip . \
    -x "*.pyc" -x "*__pycache__*" -x "*.git*" \
    -x "package-lock.json" -x "uv.lock" -x "pyproject.toml" -x "README.md"
cd ..
echo "✓ Blender addon built"

# Build Krita plugin
echo "Building Krita plugin..."
mkdir -p $BUILD_DIR/pykrita
cp -r Krita/BlenderKritaLayerTransfer $BUILD_DIR/pykrita/
cp Krita/BlenderKritaLayerTransfer.desktop $BUILD_DIR/pykrita/
if [ -f "Krita/Manual.html" ]; then
    cp Krita/Manual.html $BUILD_DIR/pykrita/BlenderKritaLayerTransfer/
fi
cd $BUILD_DIR
zip -r ../$RELEASE_DIR/blender_krita_layer_transfer_krita_v${VERSION}.zip pykrita/ \
    -x "*.pyc" -x "*__pycache__*" -x "*.git*" -x "*test*.py"
cd ..
echo "✓ Krita plugin built"

# Build complete package
echo "Building complete package..."
mkdir -p $BUILD_DIR/complete
cp -r Blender $BUILD_DIR/complete/
cp -r Krita $BUILD_DIR/complete/
cp README.md LICENSE $BUILD_DIR/complete/
cd $BUILD_DIR/complete
zip -r ../../$RELEASE_DIR/blender_krita_layer_transfer_complete_v${VERSION}.zip . \
    -x "*.pyc" -x "*__pycache__*" -x "*.git*" -x "*test*.py" \
    -x "*/pyproject.toml" -x "*/pyrightconfig.json" \
    -x "*/package-lock.json" -x "*/uv.lock"
cd ../..
echo "✓ Complete package built"

# Clean build directory
rm -rf $BUILD_DIR

echo ""
echo "Release packages created in $RELEASE_DIR/:"
ls -lh $RELEASE_DIR/
echo ""
echo "Done!"