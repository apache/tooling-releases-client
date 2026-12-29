# apache-releases-client

This is a command-line client for the Apache Trusted Releases (ATR) platform, utilising the ATR API to perform actions. The ATR provides Apache Software Foundation (ASF) participants with an easy way to release software. The goal of this client is to make things even easier, especially for those who prefer command-line interface (CLI) or terminal user interface (TUI) workflows.

This project is maintained by ASF Tooling. The client can take a release from its first draft to its announcement, apart from resolving an email vote, which is done on the ATR website. We have focused on the CLI first, and a TUI remains a long-term goal.

Please feedback to the ASF Tooling mailing list, or the `#apache-trusted-releases` Slack. We welcome contributions already, and you may file issues or create pull requests. To assist us in reviewing your code, please adhere to our style guidelines as noted in the codebase. Thank you.

The ATR API is not stable, so please do not rely on its schema. The client CLI is also not stable, so please do not use it in unattended scripts.

## Quick Start

1. Installation of **atr** client from within a target directory.

   ```
   python3 -m venv venv
   source venv/bin/activate
   pip3 install -U pip setuptools wheel
   pip3 install git+https://github.com/apache/tooling-releases-client
   atr --version
   ```

2. Configuration

   ```
   atr login
   ```

   The `atr login` command opens the ATR site in your browser. Sign in there with your ASF account and approve, and the client stores your ASF ID, a new personal access token (PAT), and a JWT in its configuration file. ATR emails you when the PAT is created, and you can revoke it on the Tokens page of the ATR site. The browser has to be on the same computer as the client, because ATR hands the result to the client on a local port.

   The first time, check the account that the client says it has signed in as. After that, `atr login` only accepts the account in `asf.uid`, and ATR revokes the PAT of your previous `atr login` when it issues the new one. To change account, name it: `atr login <asf id>`. Do not share the address that your browser is sent to after you approve.

   On a computer without a browser, such as a server that you reach over SSH, or in a script, create a PAT on the Tokens page of the ATR site and configure the client by hand instead:

   ```
   atr set asf.uid <your asf id>
   atr set tokens.pat
   atr jwt refresh
   ```

   The `atr set tokens.pat` command prompts for your PAT from the ATR site, without echoing it. In scripts, pipe the PAT to `atr set tokens.pat --stdin` instead. Do not pass the PAT as a command line argument, because it would then be recorded in your shell history and exposed to other local processes.

If you do not have a compatible version of Python (we currently require 3.12 or higher), then you can try using the following commands:

```
curl -LsSf https://astral.sh/uv/install.sh | sh
uv tool install "apache-trusted-releases @ git+https://github.com/apache/tooling-releases-client"
```

And you should then have an `atr` command available. You can then follow the [release process guide](https://github.com/apache/tooling-releases-client/blob/main/RELEASE-PROCESS.md) to learn how to make a release using the client.

## Development

Run `uv run prek install` once after cloning. Its hooks run the linters on every commit, and add the type checks and tests on every push. The tests that need a running ATR server are left to CI.
