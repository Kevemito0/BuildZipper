using System;
using System.IO;
using UnityEditor;
using UnityEngine;

namespace BuildZipper.Editor
{
    /// <summary>
    /// Project settings, saved to ProjectSettings/BuildZipperSettings.json so they can be committed.
    /// The buildZipper tool folder differs per computer, so it is kept in EditorPrefs instead.
    /// </summary>
    [Serializable]
    public class BuildZipperSettings
    {
        const string SettingsPath = "ProjectSettings/BuildZipperSettings.json";
        const string ToolPathKey = "BuildZipper.ToolPath";

        public string outputFolder = "Builds";
        public string configFile = "config.json";
        public bool buildWindows = true;
        public bool buildMac = true;
        public bool buildLinux;
        public bool developmentBuild;
        public bool uploadToDrive = true;
        public bool uploadToGitHub = true;
        public bool autoUploadManualBuilds;

        static BuildZipperSettings s_Instance;

        public static BuildZipperSettings Instance
        {
            get
            {
                if (s_Instance == null)
                    s_Instance = Load();
                return s_Instance;
            }
        }

        public static string ToolPath
        {
            get => EditorPrefs.GetString(ToolPathKey, "");
            set => EditorPrefs.SetString(ToolPathKey, value ?? "");
        }

        static BuildZipperSettings Load()
        {
            var settings = new BuildZipperSettings();
            if (File.Exists(SettingsPath))
            {
                try
                {
                    JsonUtility.FromJsonOverwrite(File.ReadAllText(SettingsPath), settings);
                }
                catch (Exception e)
                {
                    Debug.LogWarning($"[BuildZipper] Could not read {SettingsPath}, using default settings: {e.Message}");
                }
            }
            return settings;
        }

        public void Save()
        {
            File.WriteAllText(SettingsPath, JsonUtility.ToJson(this, true));
        }
    }
}
