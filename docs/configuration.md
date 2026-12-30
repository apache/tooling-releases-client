# Configuration

The ATR client keeps its settings in a single YAML file called `atr.yaml`. This page lists everything that can be set in that file.

## Where the file is

The location depends on your operating system. To find it, run:

```
atr config path
```

On macOS, for example, it is at:

```
/Users/$USER/Library/Application Support/atr/atr.yaml
```

To use a different file, set the `ATR_CLIENT_CONFIG_PATH` environment variable to its path.

The file is created the first time that you set a value, readable only by you, and is removed again if you drop every value in it.

## Reading and changing settings

Settings are named using dot notation, with the section first and the key second, such as `asf.uid`.

| Command | What it does |
| --- | --- |
| `atr set <name> <value>` | Set a value. |
| `atr set <name>` | Prompt for the value without echoing it. Use this for secrets. |
| `atr set <name> --stdin` | Read the value from standard input, for use in scripts. |
| `atr show <name>` | Print a value. |
| `atr drop <name>` | Remove a value. |
| `atr config file` | Print the whole file. |

You can also edit the file by hand. The client validates it strictly: an unknown section or key, or a value of the wrong type, makes the client report the file as invalid.

## Settings

| Name | Type | Default | Purpose |
| --- | --- | --- | --- |
| `asf.uid` | string | none | Your short ASF username, such as `sbp`. Required for most commands. |
| `atr.host` | string | `releases.apache.org` | The ATR server to talk to, optionally with a port. By default this is https://releases.apache.org. |
| `output.json` | boolean | `false` | Print results as JSON instead of human readable messages. |
| `output.stderr_to_stdout` | boolean | `false` | Write warnings and errors to standard output instead of standard error. |
| `signing.key` | string | none | Path to the OpenPGP secret key file that `atr sign` uses when `--key` is not given. |
| `tokens.pat` | string | none | Your Personal Access Token from the ATR site. Secret. |
| `tokens.jwt` | string | none | A short lived token that the client obtains using the PAT. Secret, and managed by the client. |

### asf.uid

Your ASF username, without `@apache.org`.

```
atr set asf.uid "$ASF_UID"
```

### atr.host

When this is not set, the client uses the production ATR server at https://releases.apache.org.

The value is a host name, optionally followed by a port, and not a URL: do not include `https://`. The client always connects over HTTPS. Certificate verification is turned off when the host is `localhost.apache.org` or `127.0.0.1`, which is intended for developing against a local ATR server.

```
atr set atr.host localhost.apache.org:8080
```

### output.json

When this is `true`, commands that would print a message print the underlying JSON on one line instead.

```
atr set output.json true
```

### output.stderr_to_stdout

Warnings and errors normally go to standard error, so that they stay separate from results when you pipe or capture output. Set this to `true` if you would rather see them in the same stream without adding `2>&1` to each command.

```
atr set output.stderr_to_stdout true
```

Leave this off if you parse the output of commands, such as with `output.json`, because warnings would then be mixed in with the results.

### signing.key

The key file must be an ASCII armored export of a secret key. Keep it readable only by you.

```
atr set signing.key ~/signing-key.asc
```

### tokens.pat

Create a PAT on the Tokens page of the ATR site, then store it using the prompt:

```
atr set tokens.pat
```

In scripts, pipe the PAT to `atr set tokens.pat --stdin`. Do not pass the PAT as a command line argument, because it would then be recorded in your shell history and exposed to other local processes.

### tokens.jwt

You do not normally set this yourself. The client stores a JWT here when you run `atr jwt refresh`, and replaces it automatically when it expires.

## Example file

```yaml
asf:
  uid: sbp
atr:
  host: releases.apache.org
output:
  json: false
  stderr_to_stdout: false
signing:
  key: /Users/sbp/signing-key.asc
tokens:
  pat: <your PAT>
  jwt: <managed by the client>
```
