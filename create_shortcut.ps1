# Create a Windows desktop shortcut to the batch launcher
$desktop = [Environment]::GetFolderPath('Desktop')
$target = "D:\P. Dict\Mrket\Trade\run_traderoot.bat"
$shortcutPath = Join-Path $desktop "TradeRoot Terminal.lnk"
try {
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($shortcutPath)
    $Shortcut.TargetPath = $target
    $Shortcut.WorkingDirectory = "D:\P. Dict\Mrket\Trade"
    $Shortcut.WindowStyle = 1
    $Shortcut.IconLocation = "%SystemRoot%\\System32\\shell32.dll, 1"
    $Shortcut.Save()
    Write-Output "Created shortcut: $shortcutPath"
} catch {
    Write-Error "Failed to create shortcut: $_"
    exit 1
}
