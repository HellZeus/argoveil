# Second lecteur : texte lu par Windows sur chaque .jpg du dossier, une ligne par ligne, dans un .txt à côté
param([string]$dossier)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
[void][Windows.Storage.StorageFile,Windows.Foundation,ContentType=WindowsRuntime]
$m=([System.WindowsRuntimeSystemExtensions].GetMethods()|?{$_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function Wait-Op($op,$t){$k=$m.MakeGenericMethod($t).Invoke($null,@($op));$k.Wait()|Out-Null;$k.Result}
$o=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage([Windows.Globalization.Language,Windows.Foundation,ContentType=WindowsRuntime]::new('fr-FR'))
if(-not $o){$o=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()}  # Windows sans lecture du français
if(-not $o){exit 1}
Get-ChildItem $dossier -Filter *.jpg | % {
 $f=Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($_.FullName)) ([Windows.Storage.StorageFile])
 $s=Wait-Op ($f.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
 $d=Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($s)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $b=Wait-Op ($d.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $r=Wait-Op ($o.RecognizeAsync($b)) ([Windows.Media.Ocr.OcrResult])
 [IO.File]::WriteAllText(($_.FullName -replace 'jpg$','txt'),(($r.Lines | % Text) -join "`n")); $s.Dispose() }
