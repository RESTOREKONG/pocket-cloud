Set fso = CreateObject("Scripting.FileSystemObject")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
Set shell = CreateObject("WScript.Shell")
shell.CurrentDirectory = baseDir

exePath = baseDir & "\PocketVault.exe"
pywPath = baseDir & "\.venv\Scripts\pythonw.exe"
batPath = baseDir & "\Install.bat"

If fso.FileExists(exePath) Then
    shell.Run Chr(34) & exePath & Chr(34), 1, False
ElseIf fso.FileExists(pywPath) Then
    shell.Run Chr(34) & pywPath & Chr(34) & " " & Chr(34) & baseDir & "\host\launcher.py" & Chr(34), 0, False
Else
    shell.Run Chr(34) & batPath & Chr(34), 1, False
End If
