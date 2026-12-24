// Windows PowerShell 5.1 loads these helpers with Add-Type.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace RM27 {
    public static class ProductWindows {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct ProcessEntry {
            public uint Size, Usage;
            public int Id;
            public UIntPtr DefaultHeap;
            public uint Module, Threads;
            public int Parent, Priority;
            public uint Flags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)]
            public string Name;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern SafeFileHandle CreateToolhelp32Snapshot(uint flags, uint pid);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool Process32First(SafeFileHandle snapshot, ref ProcessEntry entry);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool Process32Next(SafeFileHandle snapshot, ref ProcessEntry entry);

        // run.ps1 executes one GUI child directly. A snapshot is local and
        // remains available during cleanup even if the CIM service is down.
        private static List<int> ChildIds(int launcher) {
            var ids = new List<int>();
            using (var snapshot = CreateToolhelp32Snapshot(2 /* TH32CS_SNAPPROCESS */, 0)) {
                if (snapshot.IsInvalid) throw new Win32Exception();
                var entry = new ProcessEntry { Size = (uint)Marshal.SizeOf(typeof(ProcessEntry)) };
                if (!Process32First(snapshot, ref entry)) throw new Win32Exception();
                do {
                    if (entry.Parent == launcher &&
                        string.Equals(entry.Name, "RM27_Client.exe", StringComparison.OrdinalIgnoreCase))
                        ids.Add(entry.Id);
                } while (Process32Next(snapshot, ref entry));
                if (Marshal.GetLastWin32Error() != 18 /* ERROR_NO_MORE_FILES */) throw new Win32Exception();
                return ids;
            }
        }

        public static Process Child(Process launcher) {
            // An orphan may still carry a previous launcher's recycled PID.
            foreach (int pid in ChildIds(launcher.Id)) {
                Process child = null;
                bool matched = false;
                try {
                    child = Process.GetProcessById(pid);
                    // Pin this instance and recheck the exact pair before returning it.
                    matched = child.Handle != IntPtr.Zero && !child.HasExited &&
                              child.StartTime >= launcher.StartTime &&
                              (!launcher.HasExited || child.StartTime <= launcher.ExitTime) &&
                              ChildIds(launcher.Id).Contains(pid);
                    if (matched) return child;
                } catch (ArgumentException) {
                    // The child exited between enumeration and lookup.
                } catch (Win32Exception error) {
                    // A previous launcher's process may be inaccessible or already gone.
                    if (error.NativeErrorCode != 5 && error.NativeErrorCode != 87) throw;
                } catch (InvalidOperationException) {
                    if (child == null || !child.HasExited) throw;
                } finally {
                    if (child != null && !matched) child.Dispose();
                }
            }
            return null;
        }

        private delegate bool Visit(IntPtr hwnd, IntPtr state);
        [DllImport("user32.dll")]
        private static extern bool EnumWindows(Visit visit, IntPtr state);
        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int owner);
        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hwnd);
        [DllImport("user32.dll")]
        private static extern IntPtr GetWindow(IntPtr hwnd, uint command);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int size);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        public static extern bool PostMessage(IntPtr hwnd, uint message, IntPtr w, IntPtr l);

        public static bool OwnedBy(IntPtr hwnd, int pid) {
            int owner;
            return GetWindowThreadProcessId(hwnd, out owner) != 0 && owner == pid;
        }

        // For cleanup only, an empty title selects a named top-level
        // window of the same child even if the configuration was rejected.
        public static IntPtr Find(int pid, string title) {
            IntPtr found = IntPtr.Zero;
            EnumWindows(delegate(IntPtr hwnd, IntPtr state) {
                if (!OwnedBy(hwnd, pid) || !IsWindowVisible(hwnd) ||
                    GetWindow(hwnd, 4 /* GW_OWNER */) != IntPtr.Zero) return true;
                // One extra character rules out a longer title with the expected prefix.
                var name = new StringBuilder(title.Length + 2);
                if (GetWindowText(hwnd, name, name.Capacity) > 0 &&
                    (title.Length == 0 || name.ToString() == title)) found = hwnd;
                return found == IntPtr.Zero;
            }, IntPtr.Zero);
            return found;
        }
    }
}
