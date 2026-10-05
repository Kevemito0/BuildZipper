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

        [MenuItem("Tools/Build Zipper/Pencereyi Aç", priority = 0)]
        public static void Open()
        {
            var window = GetWindow<BuildZipperWindow>("Build Zipper");
            window.minSize = new Vector2(380, 560);
        }

        [MenuItem("Tools/Build Zipper/Build Al + Yükle", priority = 20)]
        static void BuildAndUploadMenu() => BuildZipperRunner.BuildAll(true, null);

        [MenuItem("Tools/Build Zipper/Sadece Build Al", priority = 21)]
        static void BuildOnlyMenu() => BuildZipperRunner.BuildAll(false, null);

        [MenuItem("Tools/Build Zipper/Mevcut Build'i Yükle", priority = 22)]
        static void UploadExistingMenu() => BuildZipperRunner.UploadExisting(null);

        void OnGUI()
        {
            var settings = BuildZipperSettings.Instance;
            m_Scroll = EditorGUILayout.BeginScrollView(m_Scroll);

            DrawVersion();

            EditorGUILayout.Space();
            EditorGUI.BeginChangeCheck();
            EditorGUILayout.LabelField("Platformlar", EditorStyles.boldLabel);
            settings.buildWindows = EditorGUILayout.ToggleLeft("Windows (64-bit)", settings.buildWindows);
            settings.buildMac = EditorGUILayout.ToggleLeft("macOS", settings.buildMac);
            settings.developmentBuild = EditorGUILayout.ToggleLeft("Development Build", settings.developmentBuild);

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Yükleme", EditorStyles.boldLabel);
            settings.uploadToDrive = EditorGUILayout.ToggleLeft("Google Drive'a yükle", settings.uploadToDrive);
            settings.uploadToGitHub = EditorGUILayout.ToggleLeft("GitHub Releases'a yükle", settings.uploadToGitHub);
            settings.autoUploadManualBuilds = EditorGUILayout.ToggleLeft(
                new GUIContent("File > Build Settings'ten alınan build'leri de yükle",
                    "Açıksa normal yoldan aldığın her Windows/macOS build'i de mevcut versiyonla yüklenir."),
                settings.autoUploadManualBuilds);

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Klasörler", EditorStyles.boldLabel);
            settings.outputFolder = EditorGUILayout.TextField(
                new GUIContent("Build klasörü", "Proje klasörüne göre. Build'ler <klasör>/<versiyon>/Windows ve /macOS altına alınır."),
                settings.outputFolder);
            settings.configFile = EditorGUILayout.TextField(
                new GUIContent("Ayar dosyası", "buildZipper klasöründeki ayar dosyası. Birden fazla oyun için farklı dosyalar kullanabilirsin."),
                settings.configFile);
            if (EditorGUI.EndChangeCheck())
                settings.Save();

            DrawToolFolder();

            EditorGUILayout.Space();
            EditorGUILayout.LabelField("Release notu (isteğe bağlı)", EditorStyles.boldLabel);
            m_Notes = EditorGUILayout.TextArea(m_Notes, GUILayout.MinHeight(48));

            EditorGUILayout.Space();
            DrawActions();

            EditorGUILayout.EndScrollView();
        }

        static void DrawVersion()
        {
            EditorGUILayout.LabelField("Sürüm", EditorStyles.boldLabel);
            EditorGUILayout.LabelField("Ürün adı", PlayerSettings.productName);

            EditorGUI.BeginChangeCheck();
            string version = EditorGUILayout.TextField("Versiyon", PlayerSettings.bundleVersion);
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
                    new GUIContent("buildZipper klasörü", "buildZipper reposunu indirdiğin klasör (içinde setup.bat / setup.sh var)."),
                    BuildZipperSettings.ToolPath);
                if (EditorGUI.EndChangeCheck())
                    BuildZipperSettings.ToolPath = path.Trim();

                if (GUILayout.Button("Seç...", GUILayout.Width(60)))
                {
                    string picked = EditorUtility.OpenFolderPanel("buildZipper klasörünü seçin", BuildZipperSettings.ToolPath, "");
                    if (!string.IsNullOrEmpty(picked))
                    {
                        BuildZipperSettings.ToolPath = picked;
                        GUI.FocusControl(null);
                    }
                }
            }

            string tool = BuildZipperRunner.FindToolFolder();
            if (tool == null)
                EditorGUILayout.HelpBox("buildZipper klasörü bulunamadı. Repoyu indirdiğin klasörü seç (içinde setup.bat / setup.sh olan).", MessageType.Warning);
            else if (BuildZipperRunner.FindPython(tool) == null)
                EditorGUILayout.HelpBox("Python ortamı kurulmamış. " + tool + " içindeki setup dosyasını bir kez çalıştır.", MessageType.Warning);
            else if (!File.Exists(BuildZipperRunner.ConfigPath(tool)))
                EditorGUILayout.HelpBox("Ayar dosyası yok: " + BuildZipperRunner.ConfigPath(tool), MessageType.Warning);
            else
                EditorGUILayout.HelpBox("Hazır: " + tool, MessageType.Info);
        }

        void DrawActions()
        {
            bool busy = EditorApplication.isCompiling || BuildPipeline.isBuildingPlayer;
            using (new EditorGUI.DisabledScope(busy))
            {
                if (GUILayout.Button("Build Al + Yükle", GUILayout.Height(36)))
                    Defer(() => BuildZipperRunner.BuildAll(true, m_Notes));

                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Sadece Build Al"))
                        Defer(() => BuildZipperRunner.BuildAll(false, null));
                    if (GUILayout.Button("Mevcut Build'i Yükle"))
                        Defer(() => BuildZipperRunner.UploadExisting(m_Notes));
                }

                EditorGUILayout.Space();
                using (new EditorGUILayout.HorizontalScope())
                {
                    if (GUILayout.Button("Google'a Giriş Yap"))
                        Defer(() => BuildZipperRunner.RunToolCommand("auth"));
                    if (GUILayout.Button("Ayarları Kontrol Et"))
                        Defer(() => BuildZipperRunner.RunToolCommand("check"));
                    if (GUILayout.Button("Build Klasörünü Aç"))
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
