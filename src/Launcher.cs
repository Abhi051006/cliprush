using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Threading;

namespace ClipRush
{
    class Program
    {
        static Process serverProcess = null;

        static void Main(string[] args)
        {
            Console.Title = "ClipRush Studio — Local AI Shorts Production Workstation";
            Console.ForegroundColor = ConsoleColor.Magenta;

            Console.WriteLine(@"
   ██████╗██╗     ██╗██████╗ ██████╗ ██╗   ██╗███████╗██╗  ██╗
  ██╔════╝██║     ██║██╔══██╗██╔══██╗██║   ██║██╔════╝██║  ██║
  ██║     ██║     ██║██████╔╝██████╔╝██║   ██║███████╗███████║
  ██║     ██║     ██║██╔═══╝ ██╔══██╗██║   ██║╚════██║██╔══██║
  ╚██████╗███████╗██║██║     ██║  ██║╚██████╔╝███████║██║  ██║
   ╚═════╝╚══════╝╚═╝╚═╝     ╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═╝
");
            Console.ForegroundColor = ConsoleColor.Cyan;
            Console.WriteLine("  ===============================================================");
            Console.WriteLine("   Local-First AI Shorts Production Workstation (FastAPI + CUDA)");
            Console.WriteLine("  ===============================================================\n");
            Console.ResetColor();

            // Locate ClipRush installation root
            string appDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\', '/');
            string pythonExe = Path.Combine(appDir, ".venv", "Scripts", "python.exe");

            if (!File.Exists(pythonExe))
            {
                // Fallback: check working directory
                string cwd = Directory.GetCurrentDirectory();
                string cwdPython = Path.Combine(cwd, ".venv", "Scripts", "python.exe");
                if (File.Exists(cwdPython))
                {
                    appDir = cwd;
                    pythonExe = cwdPython;
                }
                else
                {
                    Console.ForegroundColor = ConsoleColor.Red;
                    Console.WriteLine("[!] Error: Python virtual environment not found!");
                    Console.WriteLine("    Expected: " + pythonExe);
                    Console.WriteLine("\nPress any key to exit...");
                    Console.ReadKey();
                    return;
                }
            }

            Directory.SetCurrentDirectory(appDir);
            Console.ForegroundColor = ConsoleColor.Yellow;
            Console.WriteLine("[*] ClipRush Root: " + appDir);
            Console.WriteLine("[*] Python Engine: " + pythonExe);
            Console.ResetColor();

            // Hook exit event to cleanly terminate child processes
            AppDomain.CurrentDomain.ProcessExit += (s, e) => CleanExit();
            Console.CancelKeyPress += (s, e) => CleanExit();

            // Check if server is already running
            if (!IsServerOnline("http://127.0.0.1:8000/api/health"))
            {
                Console.ForegroundColor = ConsoleColor.Green;
                Console.WriteLine("[*] Starting ClipRush server daemon on http://127.0.0.1:8000 ...");
                Console.ResetColor();

                ProcessStartInfo psi = new ProcessStartInfo
                {
                    FileName = pythonExe,
                    Arguments = "-m uvicorn backend.main:app --host 127.0.0.1 --port 8000",
                    WorkingDirectory = appDir,
                    UseShellExecute = false,
                    CreateNoWindow = false
                };

                try
                {
                    serverProcess = Process.Start(psi);
                }
                catch (Exception ex)
                {
                    Console.ForegroundColor = ConsoleColor.Red;
                    Console.WriteLine("[!] Failed to launch uvicorn: " + ex.Message);
                    Console.ResetColor();
                    return;
                }
            }
            else
            {
                Console.ForegroundColor = ConsoleColor.Green;
                Console.WriteLine("[+] ClipRush server is already running on http://127.0.0.1:8000");
                Console.ResetColor();
            }

            // Wait for server health
            Console.Write("[*] Waiting for engine initialization");
            bool online = false;
            for (int i = 0; i < 40; i++)
            {
                Thread.Sleep(500);
                Console.Write(".");
                if (IsServerOnline("http://127.0.0.1:8000/api/health"))
                {
                    online = true;
                    break;
                }
            }
            Console.WriteLine();

            if (online)
            {
                Console.ForegroundColor = ConsoleColor.Green;
                Console.WriteLine("[+] Engine Online! Opening default browser to http://127.0.0.1:8000 ...\n");
                Console.ResetColor();

                try
                {
                    Process.Start(new ProcessStartInfo("http://127.0.0.1:8000") { UseShellExecute = true });
                }
                catch
                {
                    Process.Start("cmd.exe", "/c start http://127.0.0.1:8000");
                }

                Console.ForegroundColor = ConsoleColor.Cyan;
                Console.WriteLine("----------------------------------------------------------------");
                Console.WriteLine(" ClipRush Studio is active at http://127.0.0.1:8000");
                Console.WriteLine(" Keep this window open while using ClipRush.");
                Console.WriteLine(" Close this window or press Ctrl+C anytime to stop the studio.");
                Console.WriteLine("----------------------------------------------------------------\n");
                Console.ResetColor();

                if (serverProcess != null && !serverProcess.HasExited)
                {
                    serverProcess.WaitForExit();
                }
                else
                {
                    Console.WriteLine("Press Enter to exit launcher...");
                    Console.ReadLine();
                }
            }
            else
            {
                Console.ForegroundColor = ConsoleColor.Red;
                Console.WriteLine("\n[!] Timed out waiting for server to start. Please check logs/.");
                Console.WriteLine("Press any key to exit...");
                Console.ReadKey();
            }
        }

        static bool IsServerOnline(string url)
        {
            try
            {
                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(url);
                req.Timeout = 800;
                req.Method = "GET";
                using (HttpWebResponse resp = (HttpWebResponse)req.GetResponse())
                {
                    return resp.StatusCode == HttpStatusCode.OK;
                }
            }
            catch
            {
                return false;
            }
        }

        static void CleanExit()
        {
            if (serverProcess != null && !serverProcess.HasExited)
            {
                try
                {
                    serverProcess.Kill();
                }
                catch { }
            }
        }
    }
}
