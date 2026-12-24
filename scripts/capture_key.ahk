#Requires AutoHotkey v2.0
#SingleInstance Off
#NoTrayIcon

; KeyForge one-shot physical key capture helper
; Usage: AutoHotkey64.exe capture_key.ahk <output_json_path> [timeout_seconds]

if (A_Args.Length < 1)
    ExitApp(1)

outFile := A_Args[1]
timeoutSec := A_Args.Length >= 2 ? Number(A_Args[2]) : 10
if (timeoutSec < 1)
    timeoutSec := 10

ih := InputHook("L0 T" . timeoutSec)
ih.KeyOpt("{All}", "ES")
ih.Start()
ih.Wait()

JsonEscape(str) {
    str := StrReplace(str, "\", "\\")
    str := StrReplace(str, '"', '\"')
    str := StrReplace(str, "`n", "\n")
    str := StrReplace(str, "`r", "\r")
    str := StrReplace(str, "`t", "\t")
    return str
}

if (ih.EndReason = "EndKey") {
    keyName := ih.EndKey
    vkNum := GetKeyVK(keyName)
    scNum := GetKeySC(keyName)
    vkHex := vkNum ? Format("VK{:02X}", vkNum) : ""
    scHex := scNum ? Format("SC{:03X}", scNum) : ""
    json := '{"status":"ok","key":"' JsonEscape(keyName) '","vk":"' vkHex '","sc":"' scHex '"}'
} else {
    json := '{"status":"timeout"}'
}

f := FileOpen(outFile, "w", "UTF-8-RAW")
f.Write(json)
f.Close()
ExitApp(0)
