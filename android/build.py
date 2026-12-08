"""Build and verify the Campus Assistant test APK with the local Android SDK."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4
from zipfile import ZipFile, ZIP_STORED


ROOT = Path(__file__).resolve().parent


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def build(toolchain):
    jdk_matches = sorted((toolchain / 'java').glob('*/bin/javac.exe'))
    if not jdk_matches:
        raise SystemExit('JDK 17 was not found under android-toolchain/java')
    javac = jdk_matches[-1]
    java = javac.with_name('java.exe')
    keytool = javac.with_name('keytool.exe')
    sdk = toolchain / 'sdk'
    android = sdk / 'platforms/android-35/android.jar'
    tools = sdk / 'build-tools/android-15'
    aapt = tools / 'aapt2.exe'
    zipalign = tools / 'zipalign.exe'
    d8 = tools / 'lib/d8.jar'
    signer = tools / 'lib/apksigner.jar'

    cache = ROOT / '.build'
    work = cache / uuid4().hex
    out = ROOT / 'out'
    gen = work / 'gen'
    classes = work / 'classes'
    dex = work / 'dex'
    for folder in (gen, classes, dex, out):
        folder.mkdir(parents=True, exist_ok=True)
    res = shutil.copytree(ROOT / 'res', work / 'res')
    icon = res / 'drawable-nodpi/campus_mark.png'
    icon.parent.mkdir()
    shutil.copyfile(ROOT.parent / 'frontend/public/favicon-192.png', icon)

    compiled = work / 'compiled.zip'
    unsigned = work / 'unsigned.apk'
    aligned = work / 'aligned.apk'
    signed = work / 'signed.apk'
    run(aapt, 'compile', '--dir', res, '-o', compiled)
    run(aapt, 'link', '-I', android, '--manifest', ROOT / 'AndroidManifest.xml', '--java', gen, '-o', unsigned, compiled)
    sources = sorted(gen.rglob('*.java')) + sorted((ROOT / 'src').rglob('*.java'))
    run(javac, '-encoding', 'UTF-8', '--release', '8', '-classpath', android, '-d', classes, *sources)
    run(java, '-cp', d8, 'com.android.tools.r8.D8', '--min-api', '26', '--lib', android, '--output', dex, *sorted(classes.rglob('*.class')))
    with ZipFile(unsigned, 'a') as package:
        package.write(dex / 'classes.dex', 'classes.dex', ZIP_STORED)
    run(zipalign, '-f', '4', unsigned, aligned)

    # Local test signing only. Keep the same key to update the app in place.
    keystore = cache / 'campus-local.p12'
    password = 'local-campustest-android'
    if not keystore.exists():
        run(keytool, '-genkeypair', '-storetype', 'PKCS12', '-keystore', keystore,
            '-storepass', password, '-keypass', password, '-alias', 'campus-local',
            '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000', '-dname', 'CN=Campus Assistant Local')
    run(java, '-jar', signer, 'sign', '--ks', keystore, '--ks-key-alias', 'campus-local',
        '--ks-pass', 'pass:' + password, '--v4-signing-enabled', 'false', '--out', signed, aligned)
    run(java, '-jar', signer, 'verify', '--verbose', '--print-certs', signed)
    run(zipalign, '-c', '4', signed)
    run(aapt, 'dump', 'badging', signed)
    with ZipFile(signed) as package:
        assert package.testzip() is None, 'Invalid APK ZIP checksums'
        assert package.read('classes.dex').startswith(b'dex\n'), 'Missing or invalid DEX header'
    apk = out / 'Campus-Assistant.apk'
    shutil.copyfile(signed, apk)
    print(f'{apk}\nSHA-256: {hashlib.sha256(apk.read_bytes()).hexdigest()}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--toolchain', type=Path, default=ROOT.parents[1] / 'android-toolchain')
    options = parser.parse_args()
    build(options.toolchain.resolve())
