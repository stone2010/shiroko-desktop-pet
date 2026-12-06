' Shiroko desktop pet - silent launcher (no console window)
' Prefers the project-local .venv; otherwise runs setup.bat for first-time install.
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

base = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = base

venv_pyw = base & "\.venv\Scripts\pythonw.exe"
script = base & "\pet.py"
setup_bat = base & "\setup.bat"

If fso.FileExists(venv_pyw) Then
    sh.Run """" & venv_pyw & """ """ & script & """", 0, False
ElseIf fso.FileExists(setup_bat) Then
    sh.Run """" & setup_bat & """", 1, False
Else
    MsgBox "setup.bat not found. Please keep all project files together.", 48, "Shiroko Pet"
End If
