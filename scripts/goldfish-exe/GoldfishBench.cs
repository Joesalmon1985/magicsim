// "Play <Deck> Goldfish Benchmark.exe": opens a console running human-goldfish.cmd <deck> menu, from the folder the exe sits in.
// The deck comes from the exe's own name, so one source builds all four.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

static class GoldfishBench
{
    [STAThread]
    static void Main()
    {
        string exe = Path.GetFileNameWithoutExtension(Application.ExecutablePath).ToLowerInvariant();
        string deck = exe.Contains("blue") ? "bluefarm" : exe.Contains("kinnan") ? "kinnan"
                    : exe.Contains("rog") ? "rogthras" : exe.Contains("sisay") ? "sisay" : null;
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string cmd = Path.Combine(dir, "human-goldfish.cmd");
        if (deck == null || !File.Exists(cmd))
        {
            MessageBox.Show("Keep this program in the CommanderAILab-hgold folder, next to human-goldfish.cmd, " +
                            "and keep 'Blue Farm', 'Kinnan', 'RogThras' or 'Sisay' in its name.",
                            "Commander AI Lab", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        var psi = new ProcessStartInfo("cmd.exe", "/k \"\"" + cmd + "\" " + deck + " menu\"");
        psi.WorkingDirectory = dir;
        psi.UseShellExecute = true;
        Process.Start(psi);
    }
}
