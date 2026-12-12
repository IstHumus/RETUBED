// Port-added (port/REPAIRS.md #550) - NOT recovered code: where the game keeps what it writes.
//
// Without RecompLauncher nothing changes: PersistentDataPath is Application.persistentDataPath, read from Unity at every
// call exactly as the recovered code did, and RecompPrefs calls UnityEngine.PlayerPrefs with the same arguments.
// Under RecompLauncher (RECOMPLAUNCHER_DATA set: "Write only under {install} and {data}") everything goes to
// <RECOMPLAUNCHER_DATA>\userdata instead of %USERPROFILE%\AppData\LocalLow\<company>\<product>, and the game's
// PlayerPrefs keys go to <userdata>\recomp_prefs.json instead of the registry. `-recomp-userdata <folder>` on the
// command line names the folder directly (it wins over the variable).
//
// It lives in I2.Runtime because that is the lowest recovered assembly every user can reference: I2's own persistent
// storage writes here, Footlong references I2.Runtime, and no recovered assembly references the kit (the kit reaches
// this class by reflection: port/unity_test_kit/Assets/PortTest/Game/RecompPaths.cs).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace Footlong.PortCompat
{
	public static class RecompPaths
	{
		public const string DataVariable = "RECOMPLAUNCHER_DATA";
		public const string UserDataArg = "-recomp-userdata";
		public const string UserDataFolder = "userdata";

		static readonly object Gate = new object();
		static volatile bool resolved;
		static string redirect;   // null: Unity's own folder

		/// <summary>The folder the game writes into: Application.persistentDataPath, or the RecompLauncher folder.</summary>
		public static string PersistentDataPath
		{
			get
			{
				string r = Redirect;
				return r ?? Application.persistentDataPath;
			}
		}

		/// <summary>true when the game's data goes to the RecompLauncher folder (or -recomp-userdata).</summary>
		public static bool Redirected => Redirect != null;

		static string Redirect
		{
			get
			{
				if (resolved)
					return redirect;
				lock (Gate)
				{
					if (!resolved)
					{
						redirect = Resolve();
						resolved = true;
					}
				}
				return redirect;
			}
		}

		static string Resolve()
		{
			string dir = null;
			string source = null;
			try
			{
				string[] args = Environment.GetCommandLineArgs();
				for (int i = 0; i + 1 < args.Length; i++)
				{
					if (string.Equals(args[i], UserDataArg, StringComparison.OrdinalIgnoreCase) && !string.IsNullOrEmpty(args[i + 1]))
					{
						dir = args[i + 1];
						source = UserDataArg;
					}
				}
				if (dir == null)
				{
					string data = Environment.GetEnvironmentVariable(DataVariable);
					if (!string.IsNullOrEmpty(data))
					{
						dir = Path.Combine(data, UserDataFolder);
						source = DataVariable;
					}
				}
				if (dir == null)
					return null;
				dir = Path.GetFullPath(dir);
			}
			catch (Exception e)
			{
				Debug.LogError("[Recomp] user data folder: cannot read " + (source ?? "the command line") + ": " + e.Message);
				return null;
			}
			try
			{
				Directory.CreateDirectory(dir);
			}
			catch (Exception e)
			{
				// keep the folder anyway: saving there fails with the game's own messages, instead of saves landing
				// outside the launcher's folder this once and seeming lost the next time
				Debug.LogError("[Recomp] user data folder " + dir + " cannot be created: " + e.Message);
			}
			Debug.Log("[Recomp] user data folder (" + source + "): " + dir);
			return dir;
		}
	}

	/// <summary>The game's PlayerPrefs calls. Without RecompLauncher: UnityEngine.PlayerPrefs, unchanged. Under it: a small
	/// JSON file in the user data folder (recomp_prefs.json), written at every change, so nothing goes to the registry.
	/// Unity's own keys (Screenmanager *, unity.player_session*) are written by the engine itself and stay where it
	/// puts them.</summary>
	public static class RecompPrefs
	{
		public const string FileName = "recomp_prefs.json";

		static readonly object Gate = new object();
		static Dictionary<string, int> ints;
		static Dictionary<string, string> strings;

		static string FilePath => Path.Combine(RecompPaths.PersistentDataPath, FileName);

		public static int GetInt(string key)
		{
			return RecompPaths.Redirected ? GetInt(key, 0) : PlayerPrefs.GetInt(key);
		}

		public static int GetInt(string key, int defaultValue)
		{
			if (!RecompPaths.Redirected)
				return PlayerPrefs.GetInt(key, defaultValue);
			lock (Gate)
			{
				Load();
				return key != null && ints.TryGetValue(key, out int v) ? v : defaultValue;
			}
		}

		public static void SetInt(string key, int value)
		{
			if (!RecompPaths.Redirected)
			{
				PlayerPrefs.SetInt(key, value);
				return;
			}
			if (key == null)
				throw new ArgumentNullException(nameof(key));
			lock (Gate)
			{
				Load();
				strings.Remove(key);
				ints[key] = value;
				Write();
			}
		}

		public static string GetString(string key)
		{
			return RecompPaths.Redirected ? GetString(key, "") : PlayerPrefs.GetString(key);
		}

		public static string GetString(string key, string defaultValue)
		{
			if (!RecompPaths.Redirected)
				return PlayerPrefs.GetString(key, defaultValue);
			lock (Gate)
			{
				Load();
				return key != null && strings.TryGetValue(key, out string v) ? v : defaultValue;
			}
		}

		public static void SetString(string key, string value)
		{
			if (!RecompPaths.Redirected)
			{
				PlayerPrefs.SetString(key, value);
				return;
			}
			if (key == null)
				throw new ArgumentNullException(nameof(key));
			lock (Gate)
			{
				Load();
				ints.Remove(key);
				strings[key] = value ?? "";
				Write();
			}
		}

		public static bool HasKey(string key)
		{
			if (!RecompPaths.Redirected)
				return PlayerPrefs.HasKey(key);
			lock (Gate)
			{
				Load();
				return key != null && (ints.ContainsKey(key) || strings.ContainsKey(key));
			}
		}

		public static void DeleteKey(string key)
		{
			if (!RecompPaths.Redirected)
			{
				PlayerPrefs.DeleteKey(key);
				return;
			}
			if (key == null)
				return;
			lock (Gate)
			{
				Load();
				if (ints.Remove(key) | strings.Remove(key))
					Write();
			}
		}

		public static void Save()
		{
			if (!RecompPaths.Redirected)
			{
				PlayerPrefs.Save();
				return;
			}
			lock (Gate)
			{
				Load();
				Write();
			}
		}

		// ---- the file: {"ints": {"key": 1, ...}, "strings": {"key": "text", ...}} ----

		static void Load()
		{
			if (ints != null)
				return;
			ints = new Dictionary<string, int>();
			strings = new Dictionary<string, string>();
			string path = FilePath;
			try
			{
				if (!File.Exists(path))
					return;
				var p = new Parser(File.ReadAllText(path, Encoding.UTF8));
				p.ReadObject(section =>
				{
					if (section == "ints")
						p.ReadObject(k => ints[k] = (int)p.ReadNumber());
					else if (section == "strings")
						p.ReadObject(k => strings[k] = p.ReadString());
					else
						p.Skip();
				});
			}
			catch (Exception e)
			{
				Debug.LogError("[Recomp] " + path + " could not be read (" + e.Message + "); starting with no saved preferences");
				ints.Clear();
				strings.Clear();
			}
		}

		static void Write()
		{
			string path = FilePath;
			var sb = new StringBuilder();
			sb.Append("{\n  \"ints\": {");
			int n = 0;
			foreach (var kv in ints)
			{
				sb.Append(n++ == 0 ? "\n    " : ",\n    ");
				Quote(sb, kv.Key);
				sb.Append(": ").Append(kv.Value.ToString(CultureInfo.InvariantCulture));
			}
			sb.Append(n == 0 ? "},\n  \"strings\": {" : "\n  },\n  \"strings\": {");
			n = 0;
			foreach (var kv in strings)
			{
				sb.Append(n++ == 0 ? "\n    " : ",\n    ");
				Quote(sb, kv.Key);
				sb.Append(": ");
				Quote(sb, kv.Value);
			}
			sb.Append(n == 0 ? "}\n}\n" : "\n  }\n}\n");
			try
			{
				string tmp = path + ".tmp";
				File.WriteAllText(tmp, sb.ToString(), new UTF8Encoding(false));
				if (File.Exists(path))
					File.Delete(path);
				File.Move(tmp, path);
			}
			catch (Exception e)
			{
				Debug.LogError("[Recomp] " + path + " could not be written: " + e.Message);
			}
		}

		static void Quote(StringBuilder sb, string s)
		{
			sb.Append('"');
			foreach (char c in s)
			{
				switch (c)
				{
					case '"': sb.Append("\\\""); break;
					case '\\': sb.Append("\\\\"); break;
					case '\n': sb.Append("\\n"); break;
					case '\r': sb.Append("\\r"); break;
					case '\t': sb.Append("\\t"); break;
					default:
						if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
						else sb.Append(c);
						break;
				}
			}
			sb.Append('"');
		}

		// a small JSON reader: objects, strings, numbers, true / false / null and arrays (skipped)
		sealed class Parser
		{
			readonly string s;
			int i;

			public Parser(string text)
			{
				s = text;
			}

			void Ws()
			{
				while (i < s.Length && char.IsWhiteSpace(s[i])) i++;
			}

			void Expect(char c)
			{
				Ws();
				if (i >= s.Length || s[i] != c)
					throw new FormatException("'" + c + "' expected at " + i);
				i++;
			}

			bool Peek(char c)
			{
				Ws();
				return i < s.Length && s[i] == c;
			}

			public void ReadObject(Action<string> member)
			{
				Expect('{');
				if (Peek('}')) { i++; return; }
				while (true)
				{
					string key = ReadString();
					Expect(':');
					member(key);
					if (Peek(',')) { i++; continue; }
					Expect('}');
					return;
				}
			}

			public string ReadString()
			{
				Expect('"');
				var sb = new StringBuilder();
				while (true)
				{
					if (i >= s.Length) throw new FormatException("unterminated string");
					char c = s[i++];
					if (c == '"') return sb.ToString();
					if (c != '\\') { sb.Append(c); continue; }
					if (i >= s.Length) throw new FormatException("unterminated string");
					char e = s[i++];
					switch (e)
					{
						case 'n': sb.Append('\n'); break;
						case 'r': sb.Append('\r'); break;
						case 't': sb.Append('\t'); break;
						case 'b': sb.Append('\b'); break;
						case 'f': sb.Append('\f'); break;
						case 'u':
							if (i + 4 > s.Length) throw new FormatException("bad \\u escape");
							sb.Append((char)int.Parse(s.Substring(i, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture));
							i += 4;
							break;
						default: sb.Append(e); break;
					}
				}
			}

			public double ReadNumber()
			{
				Ws();
				int start = i;
				while (i < s.Length && "+-0123456789.eE".IndexOf(s[i]) >= 0) i++;
				return double.Parse(s.Substring(start, i - start), NumberStyles.Float, CultureInfo.InvariantCulture);
			}

			public void Skip()
			{
				Ws();
				if (i >= s.Length) throw new FormatException("value expected");
				char c = s[i];
				if (c == '{') ReadObject(_ => Skip());
				else if (c == '"') ReadString();
				else if (c == '[')
				{
					i++;
					if (Peek(']')) { i++; return; }
					while (true)
					{
						Skip();
						if (Peek(',')) { i++; continue; }
						Expect(']');
						return;
					}
				}
				else if (s.Length - i >= 4 && (string.CompareOrdinal(s, i, "true", 0, 4) == 0 || string.CompareOrdinal(s, i, "null", 0, 4) == 0)) i += 4;
				else if (s.Length - i >= 5 && string.CompareOrdinal(s, i, "false", 0, 5) == 0) i += 5;
				else ReadNumber();
			}
		}
	}
}
