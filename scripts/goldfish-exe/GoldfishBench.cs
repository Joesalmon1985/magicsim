// "Play <Deck> Goldfish Benchmark.exe": opens a console running human-goldfish.cmd <deck> menu, from the folder the exe sits in.
// The deck comes from the exe's own name, so one source builds all four; the benchmark set (v2, ...) comes from the
// human-goldfish.cmd next to it (benchmark 2: ..\CommanderAILab-hgold2, "Play Sisay Goldfish Benchmark 2.exe").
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
            MessageBox.Show("Keep this program in its benchmark folder (CommanderAILab-hgold, CommanderAILab-hgold2), next to human-goldfish.cmd, " +
                            "and keep 'Blue Farm', 'Kinnan', 'RogThras' or 'Sisay' in its name.",
                            "Commander AI Lab", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return;
        }
        string title = Path.GetFileNameWithoutExtension(Application.ExecutablePath);
        var psi = new ProcessStartInfo("cmd.exe", "/k \"title " + title + " & \"" + cmd + "\" " + deck + " menu\"");
        psi.WorkingDirectory = dir;
        psi.UseShellExecute = true;
        Process.Start(psi);
    }
}
