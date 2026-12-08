$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $root ".env"

if (-not (Test-Path $envPath)) {
    throw "No se encontró el archivo .env"
}

$correo = (Read-Host "Correo Gmail de NutriSalud").Trim()

if ($correo -notmatch '^[^@\s]+@gmail\.com$') {
    throw "Introduce un correo Gmail válido."
}

$securePassword = Read-Host "Contraseña de aplicación de Google" -AsSecureString

$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)

try {
    $password = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    $password = $password -replace '\s', ''

    if ($password -notmatch '^[a-zA-Z0-9]{16}$') {
        throw "La contraseña de aplicación debe tener 16 caracteres."
    }

    $config = [ordered]@{
        MAIL_ENABLED = "False"
        MAIL_SERVER = "smtp.gmail.com"
        MAIL_PORT = "587"
        MAIL_USERNAME = $correo
        MAIL_PASSWORD = $password
        MAIL_FROM = $correo
        MAIL_FROM_NAME = "NutriSalud"
        MAIL_STARTTLS = "True"
        MAIL_SSL_TLS = "False"
        MAIL_USE_CREDENTIALS = "True"
        MAIL_VALIDATE_CERTS = "True"
    }

    $lines = [System.IO.File]::ReadAllLines($envPath)
    $result = [System.Collections.Generic.List[string]]::new()
    $updated = @{}

    foreach ($line in $lines) {
        if ($line -match '^\s*([A-Z_][A-Z0-9_]*)\s*=') {
            $key = $Matches[1]

            if ($config.Contains($key)) {
                if (-not $updated.ContainsKey($key)) {
                    $result.Add("$key=$($config[$key])")
                    $updated[$key] = $true
                }
                continue
            }
        }

        $result.Add($line)
    }

    foreach ($key in $config.Keys) {
        if (-not $updated.ContainsKey($key)) {
            $result.Add("$key=$($config[$key])")
        }
    }

    $tempPath = Join-Path $root ".env.smtp.tmp"

    try {
        $utf8 = [System.Text.UTF8Encoding]::new($false)
        [System.IO.File]::WriteAllLines($tempPath, $result, $utf8)
        [System.IO.File]::Replace($tempPath, $envPath, $null)
    }
    finally {
        if (Test-Path $tempPath) {
            Remove-Item $tempPath -Force
        }
    }

    Write-Host "Configuración SMTP guardada." -ForegroundColor Green
    Write-Host "MAIL_ENABLED permanece en False."
    Write-Host "Habilita el correo manualmente antes de comprobar la conexión."
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    Remove-Variable password -ErrorAction SilentlyContinue
    Remove-Variable config -ErrorAction SilentlyContinue
    Remove-Variable result -ErrorAction SilentlyContinue
}
