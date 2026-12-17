using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace BuildZipper.Editor
{
    public class BuildZipperWindow : EditorWindow
    {
        string m_Notes = "";
        Vector2 m_Scroll;

        [MenuItem("Tools/Build Zipper/Open Window", priority = 0)]
        public static void Open()
        {
            var window = GetWindow<BuildZipperWindow>("Build Zipper");
            window.minSize = new Vector2(380, 600);
        }

        [MenuItem("Tools/Build Zipper/Build + Upload", priority = 20)]
        static void BuildAndUploadMenu() => BuildZipperRunner.BuildAll(true, null);

        [MenuItem("Tools/Build Zipper/Build Only", priority = 21)]
        static void BuildOnlyMenu() => BuildZipperRunner.BuildAll(false, null);

        [MenuItem("Tools/Build Zipper/Upload Existing Build", priority = 22)]
        static void UploadExistingMenu() => BuildZipperRunner.UploadExisting(null);

        void OnGUI()
        {
            var settings = BuildZipperSettings.Instance;
            m_Scroll = EditorGUILayout.BeginScrollView(m_Scroll);

            DrawVersion();

            EditorGUILayout.Space();
            EditorGUI.BeginChangeCheck();
            EditorGUILayout.LabelField("Platforms", EditorStyles.boldLabel);
            settings.buildWindows = EditorGUILayout.ToggleLeft("Windows (64-bit)", settings.buildWindows);
            settings.buildMac = EditorGUILayout.ToggleLeft("macOS", settings.buildMac);
            settings.buildLinux = EditorGUILayout.ToggleLeft("Linux (64-bit)", settings.buildLinux);
            settings.developmentBuild = EditorGUILayout.ToggleLeft("Development Build", settings.developmentBuild);

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Upload to", EditorStyles.boldLabel);
            settings.uploadToDrive = EditorGUILayout.ToggleLeft("Google Drive", settings.uploadToDrive);
            settings.uploadToGitHub = EditorGUILayout.ToggleLeft("GitHub Releases", settings.uploadToGitHub);
            settings.autoUploadManualBuilds = EditorGUILayout.ToggleLeft(
                new GUIContent("Also upload builds made with File > Build Settings",
                    "When on, every Windows/macOS/Linux build you make the normal way is uploaded too, under the current version."),
                settings.autoUploadManualBuilds);

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Folders", EditorStyles.boldLabel);
            settings.outputFolder = EditorGUILayout.TextField(
                new GUIContent("Build folder", "Relative to the project folder. Builds go to <folder>/<version>/Windows, /macOS and /Linux."),
                settings.outputFolder);
            settings.configFile = EditorGUILayout.TextField(
                new GUIContent("Config file", "Config file in the buildZipper folder. You can use a different one per game."),
                settings.configFile);
            if (EditorGUI.EndChangeCheck())
                settings.Save();

            DrawToolFolder();

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Release notes (optional)", EditorStyles.boldLabel);
            m_Notes = EditorGUILayout.TextArea(m_Notes, GUILayout.MinHeight(48));

            EditorGUILayout.Space();
            DrawActions();

            EditorGUILayout.EndScrollView();
        }

        static void DrawVersion()
        {
            EditorGUILayout.LabelField("Version", EditorStyles.boldLabel);
            EditorGUILayout.LabelField("Product name", PlayerSettings.productName);

            EditorGUI.BeginChangeCheck();
            string version = EditorGUILayout.TextField("Version", PlayerSettings.bundleVersion);
            if (EditorGUI.EndChangeCheck())
                PlayerSettings.bundleVersion = version.Trim();

            using (new EditorGUILayout.HorizontalScope())
            {
                GUILayout.Space(EditorGUIUtility.labelWidth + 2);
                if (GUILayout.Button("+ Patch", EditorStyles.miniButtonLeft))
                    Bump(2);
                if (GUILayout.Button("+ Minor", EditorStyles.miniButtonMid))
                    Bump(1);
                if (GUILayout.Button("+ Major", EditorStyles.miniButtonRight))
                    Bump(0);
            }
        }

        static void Bump(int part)
        {
            GUI.FocusControl(null); // let the text field show the new value
            PlayerSettings.bundleVersion = BuildZipperRunner.BumpVersion(PlayerSettings.bundleVersion, part);
        }

        static void DrawToolFolder()
        {
            using (new EditorGUILayout.HorizontalScope())
            {
                EditorGUI.BeginChangeCheck();
                string path = EditorGUILayout.TextField(
                    new GUIContent("buildZipper folder", "The folder you downloaded buildZipper to (it contains setup.bat / setup.sh). Saved per computer."),
                    BuildZipperSettings.ToolPath);
                if (EditorGUI.EndChangeCheck())
                    BuildZipperSettings.ToolPath = path.Trim();

                if (GUILayout.Button("Browse...", GUILayout.Width(70)))
                {
                    string picked = EditorUtility.OpenFolderPanel("Choose the buildZipper folder", BuildZipperSettings.ToolPath, "");
                    if (!string.IsNullOrEmpty(picked))
                    {
                        BuildZipperSettings.ToolPath = picked;
                        GUI.FocusControl(null);
                    }
                }
            }

            string tool = BuildZipperRunner.FindToolFolder();
            if (tool == null)
                EditorGUILayout.HelpBox("buildZipper folder not found. Choose the folder you downloaded buildZipper to (it contains setup.bat / setup.sh).", MessageType.Warning);
            else if (BuildZipperRunner.FindPython(tool) == null)
                EditorGUILayout.HelpBox("Python environment not installed yet. Run the setup file in " + tool + " once.", MessageType.Warning);
            else if (!File.Exists(BuildZipperRunner.ConfigPath(tool)))
                EditorGUILayout.HelpBox("No config file yet. Click 'Setup Wizard' below to create it.", MessageType.Warning);
            else
                EditorGUILayout.HelpBox("Ready: " + tool, MessageType.Info);
        }

        void DrawActions()
        {
            bool busy = EditorApplication.isCompiling || BuildPipeline.isBuildingPlayer;
            using (new EditorGUI.DisabledScope(busy))
            {
                if (GUILayout.Button("Build + Upload", GUILayout.Height(36)))
                    Defer(() => BuildZipperRunner.BuildAll(true, m_Notes));

                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Build Only"))
                        Defer(() => BuildZipperRunner.BuildAll(false, null));
                    if (GUILayout.Button("Upload Existing Build"))
                        Defer(() => BuildZipperRunner.UploadExisting(m_Notes));
                }

                EditorGUILayout.Space();
                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Setup Wizard"))
                        Defer(() => BuildZipperRunner.RunToolCommand("init"));
                    if (GUILayout.Button("Google Sign-in"))
                        Defer(() => BuildZipperRunner.RunToolCommand("auth"));
                }
                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Check Setup"))
                        Defer(() => BuildZipperRunner.RunToolCommand("check"));
                    if (GUILayout.Button("Open Build Folder"))
                        Defer(BuildZipperRunner.OpenBuildFolder);
                }
            }
        }

        // Building or showing dialogs from inside OnGUI breaks the IMGUI layout, so run on the next editor update.
        static void Defer(Action action)
        {
            EditorApplication.delayCall += () => action();
        }
    }
}
