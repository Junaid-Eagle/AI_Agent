# Agent_01 Command Configuration

Edit `commands.json` to add commands without changing the Python source.
The file is read when the application starts. Say "reload commands" to reload it
while the application is running.

## Applications

Add app names and Windows executables under `applications`:

```json
"applications": {
  "my editor": {
    "open": "code.exe",
    "close": "Code"
  }
}
```

## Custom Commands

Supported actions:

- `speak`: return a spoken response.
- `open_url`: open a website.
- `open_app`: open an entry from `applications`.
- `close_app`: close an entry from `applications`.
- `open_folder`: open a Windows folder path.

Example:

```json
{
  "phrases": ["open dashboard"],
  "match": "exact",
  "action": "open_url",
  "url": "https://example.com/dashboard",
  "response": "Opening the dashboard."
}
```

Match modes:

- `exact`: phrase must match the full recognized command.
- `contains`: phrase can appear anywhere in the command.
- `prefix`: command must begin with the phrase.

The voice parser first removes punctuation and common polite prefixes. For
example, "please open dashboard" becomes a match for "open dashboard".
