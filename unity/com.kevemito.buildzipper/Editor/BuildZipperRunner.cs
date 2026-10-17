using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
using Debug = UnityEngine.Debug;

namespace BuildZipper.Editor
{
    /// <summary>
    /// Builds the Windows / macOS players and hands them to the buildZipper Python tool,
    /// which zips them and uploads to Google Drive and GitHub Releases.
    /// The tool runs in its own terminal window so progress stays visible and the upload
    /// keeps going even if Unity recompiles scripts.
    /// </summary>
    public static class BuildZipperRunner
    {
        const string LogPrefix = "[BuildZipper] ";
        const string DialogTitle = "Build Zipper";

        static string s_PackageToolFolder;
        static bool s_PackageToolFolderSearched;

        /// <summary>True while Build Zipper itself is running BuildPipeline.BuildPlayer.</summary>
        public static bool IsBuilding { get; private set; }

        public static string ProjectRoot => Path.GetDirectoryName(Application.dataPath);

        static string TempFolder => Path.Combine(ProjectRoot, "Temp", "BuildZipper");

        // ---------- Paths ----------

        public static string VersionFolder(string version)
        {
            string output = BuildZipperSettings.Instance.outputFolder;
            if (string.IsNullOrWhiteSpace(output))
                output = "Builds";
            return Path.GetFullPath(Path.Combine(ProjectRoot, output, version));
        }

        public static string WindowsExePath(string version) =>
            Path.Combine(VersionFolder(version), "Windows", ExecutableName + ".exe");

        public static string MacAppPath(string version) =>
            Path.Combine(VersionFolder(version), "macOS", ExecutableName + ".app");

        static string ExecutableName
        {
            get
            {
                char[] invalid = Path.GetInvalidFileNameChars();
                string name = new string(PlayerSettings.productName.Where(c => !invalid.Contains(c)).ToArray()).Trim();
                return string.IsNullOrEmpty(name) ? "Game" : name;
            }
        }

        public static string FindToolFolder()
        {
            string configured = BuildZipperSettings.ToolPath;
            if (IsToolFolder(configured))
                return Path.GetFullPath(configured);

            // Installed with "Add package from disk": the package lives in <tool>/unity/com.kevemito.buildzipper
            if (!s_PackageToolFolderSearched)
            {
                s_PackageToolFolderSearched = true;
                var package = UnityEditor.PackageManager.PackageInfo.FindForAssembly(typeof(BuildZipperRunner).Assembly);
                if (package != null && !string.IsNullOrEmpty(package.resolvedPath))
                {
                    string candidate = Path.GetFullPath(Path.Combine(package.resolvedPath, "..", ".."));
                    if (IsToolFolder(candidate))
                        s_PackageToolFolder = candidate;
                }
            }
            return s_PackageToolFolder;
        }

        static bool IsToolFolder(string folder) =>
            !string.IsNullOrEmpty(folder) && File.Exists(Path.Combine(folder, "buildzipper", "__main__.py"));

        public static string FindPython(string toolFolder)
        {
            string python = Application.platform == RuntimePlatform.WindowsEditor
                ? Path.Combine(toolFolder, ".venv", "Scripts", "python.exe")
                : Path.Combine(toolFolder, ".venv", "bin", "python");
            return File.Exists(python) ? python : null;
        }

        public static string ConfigPath(string toolFolder)
        {
            string file = BuildZipperSettings.Instance.configFile;
            if (string.IsNullOrWhiteSpace(file))
                file = "config.json";
            return Path.GetFullPath(Path.Combine(toolFolder, file));
        }

        // ---------- Version ----------

        public static bool TryGetVersion(out string version)
        {
            version = (PlayerSettings.bundleVersion ?? "").Trim();
            if (version.Length > 1 && (version[0] == 'v' || version[0] == 'V') && char.IsDigit(version[1]))
                version = version.Substring(1);

            bool valid = version.Length > 0 && version[0] >= '0' && version[0] <= '9' && version.All(c =>
                (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '.' || c == '-' || c == '_' || c == '+');
            if (!valid)
            {
                Fail($"Geçersiz versiyon: '{PlayerSettings.bundleVersion}'.\nBuild Zipper penceresindeki Versiyon alanına 1.0.0 gibi bir değer yazın.");
                return false;
            }
            return true;
        }

        public static string BumpVersion(string version, int part)
        {
            string trimmed = (version ?? "").Trim().TrimStart('v', 'V');
            var numbers = trimmed.Split('.').Select(p => int.TryParse(p, out int n) ? n : 0).ToList();
            while (numbers.Count < 3)
                numbers.Add(0);
            numbers[part]++;
            for (int i = part + 1; i < numbers.Count; i++)
                numbers[i] = 0;
            return string.Join(".", numbers);
        }

        // ---------- Actions ----------

        /// <summary>Builds the selected platforms into Builds/&lt;version&gt;/ and optionally uploads them.</summary>
        public static void BuildAll(bool upload, string releaseNotes)
        {
            var settings = BuildZipperSettings.Instance;
            if (!settings.buildWindows && !settings.buildMac)
            {
                Fail("En az bir platform seçin (Windows / macOS).");
                return;
            }
            if (!TryGetVersion(out string version))
                return;
            string toolFolder = null, python = null;
            if (upload && !TryGetUploader(out toolFolder, out python))
                return;
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo())
                return;

            string[] scenes = EditorBuildSettings.scenes.Where(s => s.enabled).Select(s => s.path).ToArray();
            if (scenes.Length == 0)
            {
                Fail("Build Settings'te işaretli sahne yok.\nFile → Build Settings → 'Add Open Scenes' ile sahnelerinizi ekleyin.");
                return;
            }

            var targets = new List<BuildTarget>();
            if (settings.buildWindows)
                targets.Add(BuildTarget.StandaloneWindows64);
            if (settings.buildMac)
                targets.Add(BuildTarget.StandaloneOSX);
            // Build the active platform first so Unity has to switch platforms as little as possible.
            BuildTarget active = EditorUserBuildSettings.activeBuildTarget;
            targets.Sort((a, b) => (b == active).CompareTo(a == active));

            string windowsFolder = null, macApp = null;
            var failed = new List<string>();
            IsBuilding = true;
            try
            {
                // A failed platform doesn't stop the others; the user decides below what to upload.
                foreach (BuildTarget target in targets)
                {
                    string location = target == BuildTarget.StandaloneOSX ? MacAppPath(version) : WindowsExePath(version);
                    if (!BuildPlayer(target, location, scenes, settings.developmentBuild))
                    {
                        failed.Add(target == BuildTarget.StandaloneOSX ? "macOS" : "Windows");
                        continue;
                    }
                    if (target == BuildTarget.StandaloneOSX)
                        macApp = location;
                    else
                        windowsFolder = Path.GetDirectoryName(location);
                }
            }
            finally
            {
                IsBuilding = false;
            }

            if (windowsFolder == null && macApp == null)
                return;
            if (upload && failed.Count > 0)
            {
                string built = windowsFolder != null ? "Windows" : "macOS";
                bool uploadRest = !Application.isBatchMode && EditorUtility.DisplayDialog(DialogTitle,
                    $"{string.Join(", ", failed)} build'i başarısız oldu, {built} build'i hazır.\n\n" +
                    $"{built} build'ini şimdi yükleyeyim mi? Hatayı düzeltince 'Mevcut Build'i Yükle' ile " +
                    "diğerini aynı release'e ekleyebilirsin.",
                    $"{built}'u Yükle", "Yükleme");
                if (!uploadRest)
                    return;
            }

            if (upload)
            {
                StartUpload(toolFolder, python, version, windowsFolder, macApp, releaseNotes);
            }
            else
            {
                Debug.Log(LogPrefix + "Build'ler hazır: " + VersionFolder(version));
                EditorUtility.RevealInFinder(VersionFolder(version));
            }
        }

        /// <summary>Uploads builds that already exist in Builds/&lt;version&gt;/.</summary>
        public static void UploadExisting(string releaseNotes)
        {
            var settings = BuildZipperSettings.Instance;
            if (!TryGetVersion(out string version))
                return;
            if (!TryGetUploader(out string toolFolder, out string python))
                return;

            string windowsFolder = null, macApp = null;
            var missing = new List<string>();
            if (settings.buildWindows)
            {
                string exe = WindowsExePath(version);
                if (File.Exists(exe))
                    windowsFolder = Path.GetDirectoryName(exe);
                else
                    missing.Add(exe);
            }
            if (settings.buildMac)
            {
                string app = MacAppPath(version);
                if (Directory.Exists(app))
                    macApp = app;
                else
                    missing.Add(app);
            }

            if (windowsFolder == null && macApp == null)
            {
                Fail("Yüklenecek build bulunamadı:\n" + string.Join("\n", missing) +
                     "\n\nÖnce 'Sadece Build Al' ya da 'Build Al + Yükle' kullanın.");
                return;
            }
            if (missing.Count > 0)
                Debug.LogWarning(LogPrefix + "Şu build'ler bulunamadı, atlanıyor:\n" + string.Join("\n", missing));

            StartUpload(toolFolder, python, version, windowsFolder, macApp, releaseNotes);
        }

        /// <summary>Called after a normal File > Build Settings build when auto upload is on.</summary>
        internal static void UploadManualBuild(string windowsFolder, string macApp)
        {
            if (!TryGetVersion(out string version))
                return;
            if (!TryGetUploader(out string toolFolder, out string python))
                return;
            StartUpload(toolFolder, python, version, windowsFolder, macApp, null);
        }

        /// <summary>Runs a tool command such as "auth" or "check" in a terminal window.</summary>
        public static void RunToolCommand(string command)
        {
            if (!TryGetUploader(out string toolFolder, out string python))
                return;
            RunInTerminal(command, toolFolder, python, new List<string> { command, "--config=" + ConfigPath(toolFolder) });
        }

        public static void OpenBuildFolder()
        {
            string folder = TryGetVersion(out string version) ? VersionFolder(version) : null;
            if (folder == null || !Directory.Exists(folder))
                folder = Path.GetDirectoryName(VersionFolder("x"));
            if (!Directory.Exists(folder))
            {
                Fail("Henüz build alınmamış: " + folder);
                return;
            }
            EditorUtility.RevealInFinder(folder);
        }

        // ---------- Internals ----------

        static bool BuildPlayer(BuildTarget target, string location, string[] scenes, bool development)
        {
            bool mac = target == BuildTarget.StandaloneOSX;
            string platform = mac ? "macOS" : "Windows";
            if (!BuildPipeline.IsBuildTargetSupported(BuildTargetGroup.Standalone, target))
            {
                string module = mac ? "Mac Build Support (Mono)" : "Windows Build Support (Mono)";
                Fail($"{platform} build modülü yüklü değil.\nUnity Hub → Installs → bu Unity sürümü → ⚙ → Add modules → '{module}' ekleyip Unity'yi yeniden açın.");
                return false;
            }

            string folder = Path.GetDirectoryName(location);
            try
            {
                if (Directory.Exists(folder))
                    Directory.Delete(folder, true);
                Directory.CreateDirectory(folder);
            }
            catch (Exception e)
            {
                Fail($"Eski build klasörü silinemedi (oyun açık olabilir):\n{folder}\n{e.Message}");
                return false;
            }

            Debug.Log(LogPrefix + $"{platform} build başlıyor → {location}");
            var options = new BuildPlayerOptions
            {
                scenes = scenes,
                locationPathName = location,
                target = target,
                targetGroup = BuildTargetGroup.Standalone,
                options = development ? BuildOptions.Development : BuildOptions.None,
            };
            BuildSummary summary = BuildPipeline.BuildPlayer(options).summary;
            if (summary.result != BuildResult.Succeeded)
            {
                Fail($"{platform} build başarısız ({summary.result}, {summary.totalErrors} hata). Ayrıntılar için Console'a bakın.");
                return false;
            }
            Debug.Log(LogPrefix + $"{platform} build tamam: {summary.totalSize / (1024f * 1024f):0.0} MB, süre {summary.totalTime.ToString(@"mm\:ss")}");
            return true;
        }

        static bool TryGetUploader(out string toolFolder, out string python)
        {
            python = null;
            toolFolder = FindToolFolder();
            if (toolFolder == null)
            {
                Fail("buildZipper klasörü bulunamadı.\nTools → Build Zipper → Pencereyi Aç → 'buildZipper klasörü' alanından, repoyu indirdiğiniz klasörü seçin.");
                return false;
            }
            python = FindPython(toolFolder);
            if (python == null)
            {
                string setup = Application.platform == RuntimePlatform.WindowsEditor ? "setup.bat" : "setup.sh";
                Fail($"Python ortamı kurulmamış.\n{toolFolder} içindeki {setup} dosyasını bir kez çalıştırın.");
                return false;
            }
            if (!File.Exists(ConfigPath(toolFolder)))
            {
                Fail($"Ayar dosyası bulunamadı:\n{ConfigPath(toolFolder)}\n\nconfig.example.json dosyasını config.json adıyla kopyalayıp düzenleyin.");
                return false;
            }
            return true;
        }

        static void StartUpload(string toolFolder, string python, string version, string windowsFolder, string macApp, string releaseNotes)
        {
            var settings = BuildZipperSettings.Instance;
            var args = new List<string>
            {
                "upload",
                "--config=" + ConfigPath(toolFolder),
                "--version=" + version,
                "--name=" + PlayerSettings.productName,
                "--out-dir=" + VersionFolder(version),
                "--unity-version=" + Application.unityVersion,
            };
            if (windowsFolder != null)
                args.Add("--windows=" + windowsFolder);
            if (macApp != null)
                args.Add("--mac=" + macApp);
            if (!settings.uploadToDrive)
                args.Add("--no-drive");
            if (!settings.uploadToGitHub)
                args.Add("--no-github");
            if (!string.IsNullOrWhiteSpace(releaseNotes))
            {
                // A file keeps multi-line notes intact; they can't be passed safely on a command line.
                Directory.CreateDirectory(TempFolder);
                string notesFile = Path.Combine(TempFolder, "release-notes.txt");
                File.WriteAllText(notesFile, releaseNotes, new UTF8Encoding(false));
                args.Add("--notes-file=" + notesFile);
            }
            RunInTerminal("upload", toolFolder, python, args);
        }

        static void RunInTerminal(string name, string toolFolder, string python, List<string> args)
        {
            Directory.CreateDirectory(TempFolder);
            var command = new List<string> { python, "-u", "-m", "buildzipper" };
            command.AddRange(args);

            if (Application.platform == RuntimePlatform.WindowsEditor)
            {
                string script = Path.Combine(TempFolder, name + ".bat");
                var sb = new StringBuilder();
                sb.Append("@echo off\r\n");
                sb.Append("chcp 65001 >nul\r\n");
                sb.Append("set PYTHONIOENCODING=utf-8\r\n");
                sb.Append("set \"PYTHONPATH=" + toolFolder.Replace("%", "%%") + "\"\r\n");
                sb.Append("cd /d " + QuoteWindows(toolFolder) + "\r\n");
                sb.Append(string.Join(" ", command.Select(QuoteWindows)) + "\r\n");
                sb.Append("echo.\r\n");
                sb.Append("pause\r\n");
                File.WriteAllText(script, sb.ToString(), new UTF8Encoding(false));
                Process.Start(new ProcessStartInfo(script) { UseShellExecute = true, WorkingDirectory = toolFolder });
            }
            else if (Application.platform == RuntimePlatform.OSXEditor)
            {
                string script = Path.Combine(TempFolder, name + ".command");
                var sb = new StringBuilder();
                sb.Append("#!/bin/bash\n");
                sb.Append("export PYTHONIOENCODING=utf-8\n");
                sb.Append("export PYTHONPATH=" + QuoteShell(toolFolder) + "\n");
                sb.Append("cd " + QuoteShell(toolFolder) + "\n");
                sb.Append(string.Join(" ", command.Select(QuoteShell)) + "\n");
                sb.Append("echo\n");
                sb.Append("read -n 1 -s -r -p \"Kapatmak için bir tuşa basın...\"\n");
                sb.Append("echo\n");
                File.WriteAllText(script, sb.ToString(), new UTF8Encoding(false));
                RunAndWait("/bin/chmod", "+x \"" + script + "\"");
                Process.Start(new ProcessStartInfo("/usr/bin/open", "\"" + script + "\"") { UseShellExecute = false });
            }
            else
            {
                Fail("Bu işletim sisteminde terminal otomatik açılamıyor. Şu komutu kendiniz çalıştırın:\n" +
                     "cd " + QuoteShell(toolFolder) + " && " + string.Join(" ", command.Select(QuoteShell)));
                return;
            }

            Debug.Log(LogPrefix + "Terminal penceresi açıldı; ilerlemeyi oradan takip edin.\nKomut: " + string.Join(" ", command));
        }

        static void RunAndWait(string file, string arguments)
        {
            var info = new ProcessStartInfo(file, arguments) { UseShellExecute = false, CreateNoWindow = true };
            using (Process process = Process.Start(info))
                process?.WaitForExit(5000);
        }

        /// <summary>Quotes an argument for a .bat line (cmd + MSVCRT argument rules).</summary>
        static string QuoteWindows(string arg)
        {
            arg = (arg ?? "").Replace("\"", "'").Replace("%", "%%");
            // Backslashes right before the closing quote would escape it, so double them.
            int trailing = arg.Length - arg.TrimEnd('\\').Length;
            return "\"" + arg + new string('\\', trailing) + "\"";
        }

        static string QuoteShell(string arg) => "'" + (arg ?? "").Replace("'", "'\\''") + "'";

        static void Fail(string message)
        {
            Debug.LogError(LogPrefix + message);
            if (!Application.isBatchMode)
                EditorUtility.DisplayDialog(DialogTitle, message, "Tamam");
        }
    }
}
