' Lance le logiciel « Argoveil » sans fenêtre noire (le Python fourni, sinon celui du PATH).
Set s = CreateObject("WScript.Shell")
d = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
p = d & "\python\pythonw.exe"
If Not CreateObject("Scripting.FileSystemObject").FileExists(p) Then p = "pythonw"
s.Run """" & p & """ -X utf8 """ & d & "\app\serveur.py""", 0, False
