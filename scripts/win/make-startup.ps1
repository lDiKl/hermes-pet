$startup = [Environment]::GetFolderPath('Startup')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $startup 'HermesPet.lnk'))
$lnk.TargetPath = 'C:\Users\dmytr\hermes-pet\.venv\Scripts\pythonw.exe'
$lnk.Arguments = 'C:\Users\dmytr\hermes-pet\webpet\host.py'
$lnk.WorkingDirectory = 'C:\Users\dmytr\hermes-pet\webpet'
$lnk.Save()
Write-Output "created $startup\HermesPet.lnk"