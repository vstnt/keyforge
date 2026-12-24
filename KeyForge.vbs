' KeyForge Silent Launcher (sem piscar janela de console)
Option Explicit

Dim fso, shell, scriptDir, runPy, pythonw, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
runPy = fso.BuildPath(scriptDir, "run.py")

' Localiza pythonw.exe ou pyw.exe direto via PATH (sem shell.Exec, zero flash de console)
Function FindPythonW()
    Dim pathEnv, dirs, dirPath, exeName, candidate
    pathEnv = shell.ExpandEnvironmentStrings("%PATH%")
    dirs = Split(pathEnv, ";")

    For Each exeName In Array("pythonw.exe", "pyw.exe")
        For Each dirPath In dirs
            dirPath = Trim(dirPath)
            If Len(dirPath) > 0 Then
                If InStr(LCase(dirPath), "windowsapps") = 0 Then
                    candidate = fso.BuildPath(dirPath, exeName)
                    If fso.FileExists(candidate) Then
                        FindPythonW = candidate
                        Exit Function
                    End If
                End If
            End If
        Next
    Next

    FindPythonW = "pythonw.exe"
End Function

pythonw = FindPythonW()
shell.CurrentDirectory = scriptDir
cmd = """" & pythonw & """ """ & runPy & """"
shell.Run cmd, 0, False
