#Requires -Version 5.1
<# Native ECDSA P-256 / SHA-256 check of an executor update manifest; dot-source, then call Test-ManifestSignature.
   Runs inside the elevated update session using only .NET Framework, never user-writable code.
   Key file: JSON {"curve":"P-256","x":hex,"y":hex}. Signature file: hex of the 64-byte r||s (IEEE P1363) form.
   Produced by `gymctl release-keygen` and `gymctl release-sign`.
#>
function ConvertFrom-HexBytes([string]$Hex, [int]$Length) {
    if ($Hex -cnotmatch "^[0-9a-f]{$($Length * 2)}$") { throw 'Malformed hex value.' }
    $bytes = New-Object byte[] $Length
    for ($i = 0; $i -lt $Length; $i++) { $bytes[$i] = [Convert]::ToByte($Hex.Substring($i * 2, 2), 16) }
    return ,$bytes
}

function Read-ManifestBytes([string]$Manifest) {
    if ([string]::IsNullOrWhiteSpace($Manifest)) { throw 'Manifest path is required.' }
    $item = Get-Item -LiteralPath $Manifest
    if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Regular bounded manifest file required.'
    }
    # Deny write/delete sharing while obtaining the snapshot. All later consumers
    # receive these bytes, never a second read of the mutable staging path.
    $stream = [IO.File]::Open($item.FullName, 'Open', 'Read', 'Read')
    try {
        if ($stream.Length -lt 1 -or $stream.Length -gt 4096) { throw 'Regular bounded manifest file required.' }
        $bytes = New-Object byte[] ([int]$stream.Length)
        $offset = 0
        while ($offset -lt $bytes.Length) {
            $count = $stream.Read($bytes, $offset, $bytes.Length - $offset)
            if ($count -eq 0) { throw 'Incomplete manifest snapshot.' }
            $offset += $count
        }
        return ,$bytes
    } finally { $stream.Dispose() }
}

function Test-ManifestSignatureBytes([byte[]]$ManifestBytes, [string]$Signature, [string]$PublicKey) {
    Set-StrictMode -Version Latest
    $ErrorActionPreference = 'Stop'
    if ($null -eq $ManifestBytes -or $ManifestBytes.Length -lt 1 -or $ManifestBytes.Length -gt 4096) {
        throw 'Bounded manifest snapshot is required.'
    }
    foreach ($path in @($Signature, $PublicKey)) {
        if ([string]::IsNullOrWhiteSpace($path)) { throw 'Signature and key paths are required.' }
        $item = Get-Item -LiteralPath $path
        if ($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Length -gt 4096) {
            throw 'Regular bounded manifest, signature and key files required.'
        }
    }
    $key = [IO.File]::ReadAllText($PublicKey) | ConvertFrom-Json
    if ($null -eq $key -or $key.curve -cne 'P-256') { throw 'Pinned update key must be ECDSA P-256.' }
    if ([string]::IsNullOrWhiteSpace($key.x) -or [string]::IsNullOrWhiteSpace($key.y)) { throw 'Pinned update key coordinates missing.' }
    $parameters = New-Object Security.Cryptography.ECParameters
    $parameters.Curve = [Security.Cryptography.ECCurve+NamedCurves]::nistP256
    $point = New-Object Security.Cryptography.ECPoint
    $point.X = ConvertFrom-HexBytes $key.x 32
    $point.Y = ConvertFrom-HexBytes $key.y 32
    $parameters.Q = $point
    $ecdsa = [Security.Cryptography.ECDsa]::Create($parameters)
    try {
        $sig = ConvertFrom-HexBytes ([IO.File]::ReadAllText($Signature).Trim()) 64
        return $ecdsa.VerifyData($ManifestBytes, $sig, [Security.Cryptography.HashAlgorithmName]::SHA256)
    } finally { $ecdsa.Dispose() }
}

function Test-ManifestSignature([string]$Manifest, [string]$Signature, [string]$PublicKey) {
    $snapshot = Read-ManifestBytes $Manifest
    return Test-ManifestSignatureBytes -ManifestBytes $snapshot -Signature $Signature -PublicKey $PublicKey
}
