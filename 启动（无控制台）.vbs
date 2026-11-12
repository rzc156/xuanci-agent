Option Explicit
Dim fso, sh, base, script
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(WScript.ScriptFullName)
script = base & "\main.py"
sh.CurrentDirectory = base
On Error Resume Next
sh.Run "pythonw """ & script & """", 0, False
If Err.Number <> 0 Then
    Err.Clear
    sh.Run "python """ & script & """", 0, False
End If
