// Double-click launcher: you against the three best pilots, a new deal every time. It opens "Play the 3 best pilots.cmd" in a window
// of its own, which asks for your deck. The program may lie anywhere: next to that file, or else it looks in the play folder.
// Build with launcher\build-three-best.cmd (the C# compiler that ships with Windows); with "current" for the play folder
// CommanderAILab-race-current, whose program has a name of its own and never opens the older folder's pilots.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Windows.Forms;

[assembly: AssemblyTitle(PlayThreeBest.Title)]
[assembly: AssemblyProduct("Commander AI Lab")]

static class PlayThreeBest
{
#if CURRENT
    public const string Title = "Play the 3 best pilots (current)", Folder = "CommanderAILab-race-current";
#else
    public const string Title = "Play the 3 best pilots", Folder = "CommanderAILab-race-tested";
#endif
    const string Script = "Play the 3 best pilots.cmd";

    [STAThread]
    static int Main(string[] args)
    {
        string here = AppDomain.CurrentDomain.BaseDirectory;
        string docs = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
        foreach (string folder in new[] { here, Path.Combine(docs, "Cursor", Folder) })
        {
            string script = Path.Combine(folder, Script);
            if (!File.Exists(script)) continue;
            string rest = "";
            foreach (string a in args) rest += " \"" + a + "\"";
            Process.Start(new ProcessStartInfo("cmd.exe", "/c \"\"" + script + "\"" + rest + "\"") { WorkingDirectory = folder, UseShellExecute = true });
            return 0;
        }
        MessageBox.Show("I can't find '" + Script + "'. Put this program back in the folder " + Folder + ", next to that file.",
            Title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        return 1;
    }
}
