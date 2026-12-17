using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;

namespace BuildZipper.Editor
{
    /// <summary>
    /// When "auto upload" is enabled in the Build Zipper window, builds made through
    /// File > Build Settings are uploaded too (under the current Player Settings version).
    /// </summary>
    class BuildZipperPostBuild : IPostprocessBuildWithReport
    {
        public int callbackOrder => 1000;

        public void OnPostprocessBuild(BuildReport report)
        {
            if (BuildZipperRunner.IsBuilding || !BuildZipperSettings.Instance.autoUploadManualBuilds)
                return;

            string output = report.summary.outputPath;
            string windowsFolder = null, macApp = null, linuxFolder = null;
            switch (report.summary.platform)
            {
                case BuildTarget.StandaloneWindows:
                case BuildTarget.StandaloneWindows64:
                    windowsFolder = Path.GetDirectoryName(output);
                    break;
                case BuildTarget.StandaloneOSX:
                    macApp = output;
                    break;
                case BuildTarget.StandaloneLinux64:
                    linuxFolder = Path.GetDirectoryName(output);
                    break;
                default:
                    return;
            }

            // Wait until Unity has completely finished the build before zipping it.
            EditorApplication.delayCall += () => BuildZipperRunner.UploadManualBuild(windowsFolder, macApp, linuxFolder);
        }
    }
}
