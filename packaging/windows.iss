; Build only from the audited Windows archive via build_installer.py.
[Setup]
; The original AppId keeps existing installations upgradeable in place: Inno Setup treats a new AppId
; as a different app. It appears only in the registry. The second mutex blocks older setups too.
AppId=BenchLM.Windows.x64
AppName=Vulcaris
AppVersion={#Release}
AppPublisher=Bryan Bans
AppPublisherURL=https://github.com/bryanbans/Vulcaris
VersionInfoVersion={#Release}.0
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\Vulcaris
DefaultGroupName=Vulcaris
DisableDirPage=yes
DisableProgramGroupPage=yes
AllowNoIcons=yes
DisableReadyPage=no
DisableFinishedPage=yes
ShowLanguageDialog=no
WizardStyle=modern
SetupIconFile=..\vulcaris\ui\vulcaris.ico
UninstallDisplayIcon={app}\versions\{#Release}\Vulcaris.exe
OutputDir={#Output}
OutputBaseFilename=Vulcaris-{#Release}-windows-x64-setup
Compression=zip/1
SolidCompression=no
CloseApplications=no
RestartApplications=no
SetupMutex=Vulcaris.Windows.Setup,BenchLM.Windows.Setup
UninstallFilesDir={app}\maintenance
UsePreviousAppDir=yes

[Messages]
WizardReady=Your private AI workspace
ReadyLabel1=Install Vulcaris {#Release} for your Windows account.
ReadyLabel2a=Select Install and open to get started. No administrator access required.
ReadyLabel2b=Select Install and open to get started. No administrator access required.
ButtonInstall=&Install and open

[Files]
Source: "{#Payload}\*"; DestDir: "{app}\versions\{#Release}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{userprograms}\Vulcaris"; Filename: "{app}\versions\{#Release}\Vulcaris.exe"; WorkingDir: "{app}\versions\{#Release}"

Name: "{userprograms}\Vulcaris (previous version)"; Filename: "{code:PreviousExecutable}"; WorkingDir: "{app}\versions\{code:PreviousBuild}"; Check: HasPreviousBuild

[Run]
Filename: "{app}\versions\{#Release}\Vulcaris.exe"; WorkingDir: "{app}\versions\{#Release}"; Flags: nowait skipifsilent

[Code]
const
  RegistryKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\BenchLM.Windows.x64_is1';

var
  Fallback: String;

function PreviousBuild(Param: String): String;
begin
  Result := Fallback;
end;

function PreviousExecutable(Param: String): String;
var
  Folder: String;
begin
  Folder := ExpandConstant('{app}') + '\versions\' + Fallback;
  Result := Folder + '\Vulcaris.exe';
  if not FileExists(Result) then Result := Folder + '\BenchLM.exe';
end;

function HasPreviousBuild: Boolean;
begin
  Result := Fallback <> '';
end;

procedure InitializeWizard;
var
  Previous: String;
begin
  WizardForm.ReadyMemo.WordWrap := True;
  WizardForm.ReadyMemo.ScrollBars := ssVertical;
  if RegQueryStringValue(HKCU, RegistryKey, 'DisplayVersion', Previous) then begin
    WizardForm.ReadyLabel.Caption := 'Close Vulcaris before continuing. Your chats, models and settings stay in place.';
  end;
end;

function UpdateReadyMemo(Space, NewLine, UserInfo, Dir, SetupType, Components, Group, Tasks: String): String;
var
  Previous: String;
begin
  if RegQueryStringValue(HKCU, RegistryKey, 'DisplayVersion', Previous) then
    Result := 'Existing installation  /  ' + Previous + NewLine +
      'Close Vulcaris and its command-line tools before continuing.'
  else
    Result := 'Included with Vulcaris' + NewLine +
      'Desktop app, Start menu shortcut and command-line tools.';
  Result := Result + NewLine + NewLine +
    'Your files stay in place' + NewLine +
    'Setup leaves your models, chats and settings alone.' + NewLine + NewLine +
    'After installation' + NewLine +
    'Open Vulcaris from Start. You decide which models to download.' + NewLine + NewLine +
    'Install location' + NewLine + ExpandConstant('{app}');
end;

function Busy(const Folder: String): Boolean;
var
  Handle: TFileStream;
  FileName: String;
  I: Integer;
begin
  Result := False;
  for I := 1 to 4 do begin
    case I of
      1: FileName := Folder + '\Vulcaris.exe';
      2: FileName := Folder + '\vulcaris-cli.exe';
      3: FileName := Folder + '\BenchLM.exe';
      4: FileName := Folder + '\benchlm-cli.exe';
    end;
    if FileExists(FileName) then begin
      try
        Handle := TFileStream.Create(FileName, fmOpenReadWrite or fmShareExclusive);
        Handle.Free;
      except
        Result := True;
        exit;
      end;
    end;
  end;
end;

function HasFiles(const Root: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := True;
  if FindFirst(Root + '\*', Entry) then begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then exit;
      until not FindNext(Entry);
      Result := False;
    finally
      FindClose(Entry);
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Previous, Location, Root: String;
  OldVersion, NewVersion: Int64;
  Attempt, ProbeExit: Integer;
begin
  Result := 'Close Vulcaris and its command-line tools, then retry. Your work has not been changed.';
  Root := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
  if RegQueryStringValue(HKCU, RegistryKey, 'DisplayVersion', Previous) then begin
    if not RegQueryStringValue(HKCU, RegistryKey, 'InstallLocation', Location) or
       (CompareText(RemoveBackslashUnlessRoot(Location), Root) <> 0) or
       not StrToVersion(Previous, OldVersion) or not StrToVersion('{#Release}', NewVersion) then begin
      Result := 'Cannot verify the previous installation. Check its location in Windows Settings.';
      exit;
    end;
    if ComparePackedVersion(OldVersion, NewVersion) > 0 then begin
      Result := 'A newer version of Vulcaris is already installed.';
      exit;
    end;
    if (ExpandConstant('{param:VULCARISAUTO|no}') = 'yes') or (ExpandConstant('{param:BENCHLMAUTO|no}') = 'yes') then
      for Attempt := 1 to 40 do begin
        if not Busy(Root + '\versions\' + Previous) then break;
        Sleep(250);
      end;
    if Busy(Root + '\versions\' + Previous) then exit;
    if ComparePackedVersion(OldVersion, NewVersion) < 0 then begin
      Result := 'The new desktop could not start. Your existing version remains active. Open your previous app from Start.';
      ExtractTemporaryFile('Vulcaris.exe');
      if not Exec(ExpandConstant('{tmp}\Vulcaris.exe'), '--update-probe',
                  ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ProbeExit) or
         (ProbeExit <> 0) then exit;
      if FileExists(Root + '\versions\' + Previous + '\Vulcaris.exe') or
         FileExists(Root + '\versions\' + Previous + '\BenchLM.exe') then Fallback := Previous;
    end;
  end else if DirExists(Root) and HasFiles(Root) then begin
    Result := 'The destination already contains files. Move them to a safe location before installing Vulcaris.';
    exit;
  end;
  if Busy(Root + '\versions\{#Release}') then exit;
  Result := '';
end;

// Remove Vulcaris's own leftover one-file extraction folders. A folder still in use cannot be renamed.
procedure RemoveStaleExtractions;
var
  Entry: TFindRec;
  Temp, Folder, Stale: String;
begin
  Temp := GetTempDir;
  if FindFirst(Temp + '_MEI*', Entry) then begin
    try
      repeat
        if (Entry.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then begin
          Folder := Temp + Entry.Name;
          if FileExists(Folder + '\vulcaris\manifest.json') or
             FileExists(Folder + '\benchlm\manifest.json') then begin
            Stale := Folder + '.vulcaris-stale';
            if RenameFile(Folder, Stale) then DelTree(Stale, True, True, True);
          end else if (Pos('.vulcaris-stale', Entry.Name) > 0) or
                      (Pos('.benchlm-stale', Entry.Name) > 0) then
            DelTree(Folder, True, True, True);
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    { Retire the old shortcuts only after the new payload and shortcuts exist. }
    DeleteFile(ExpandConstant('{userprograms}\BenchLM.lnk'));
    DeleteFile(ExpandConstant('{userprograms}\BenchLM (previous version).lnk'));
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then RemoveStaleExtractions;
end;
