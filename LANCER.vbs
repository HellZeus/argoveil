' Lance le logiciel « Argoveil » sans fenêtre noire (prototype : utilise pythonw du PATH).
Set s = CreateObject("WScript.Shell")
d = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
s.Run "pythonw """ & d & "\app\serveur.py""", 0, False
