Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='pythonw.exe'" |
  Where-Object { $_.CommandLine -like '*webpet\host.py*' -or $_.CommandLine -like '*hermes-pet\pet.py*' } |
  ForEach-Object { Write-Output ("kill " + $_.ProcessId); Stop-Process -Id $_.ProcessId -Force }