[CmdletBinding()]
param(
    [switch]$Check,
    [string]$Name = 'vneuchebkamp',
    [string]$CredentialPath = (Join-Path $env:USERPROFILE '.dsh\netrun-campus.key.dpapi'),
    [string]$Python = (Join-Path $env:USERPROFILE '.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe')
)

$ErrorActionPreference = 'Stop'
$oldKey = $env:NETRUN_API_KEY
$secret = $null
$ptr = [IntPtr]::Zero
try {
    if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
        throw "Python executable not found: $Python"
    }
    if ([string]::IsNullOrWhiteSpace($env:NETRUN_API_KEY)) {
        if (-not (Test-Path -LiteralPath $CredentialPath -PathType Leaf)) {
            throw "Netrun access key is not configured. Protected key file: $CredentialPath"
        }
        $secret = (Get-Content -LiteralPath $CredentialPath -Raw).Trim() | ConvertTo-SecureString
        $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
        $env:NETRUN_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
        $ptr = [IntPtr]::Zero
    }
    if ($Check) {
        & $Python (Join-Path $PSScriptRoot 'publish_netrun.py') --check
    } else {
        & $Python (Join-Path $PSScriptRoot 'package_netrun.py')
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & $Python (Join-Path $PSScriptRoot 'publish_netrun.py') --name $Name
    }
    exit $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    $env:NETRUN_API_KEY = $oldKey
    if ($ptr -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
    if ($null -ne $secret) { $secret.Dispose() }
}
