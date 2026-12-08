# Support

This page says where to get help with Lynter and where to file what. Lynter is maintained in the open on GitHub. Every question and report goes through the repository, where the next person with the same problem can find it.

## Before You Ask

- Read the [documentation](https://lynter.dev/docs/) and the [configuration reference](docs/lynter-yaml.md). The [command line reference](https://lynter.dev/docs/cli/) lists every flag and exit code.
- Check the [changelog](CHANGELOG.md) for what has shipped.
- Search the existing [issues](https://github.com/klappe-pm/lynter/issues), open and closed.

## Where to File

| what you have | where it goes |
| --- | --- |
| a bug: Lynter did something other than what the documentation says | a [bug report](https://github.com/klappe-pm/lynter/issues/new?template=bug_report.md) with the command you ran, what you expected, what happened and the output of `lynter --version` |
| a question about configuring or using Lynter | a [question](https://github.com/klappe-pm/lynter/issues/new?template=question.md) with what you are trying to do and what you tried |
| a request for a feature, a rule, a language or an integration | a [feature request](https://github.com/klappe-pm/lynter/issues/new?template=feature_request.md) describing the need before any code; see [Contributing](CONTRIBUTING.md) |
| a mistake or gap in the documentation | a [documentation request](https://github.com/klappe-pm/lynter/issues/new?template=documentation_request.md), or a pull request against the page in `docs/` or `packages/site/content/` |
| a suspected security vulnerability | a private report as described in [SECURITY.md](SECURITY.md) at <https://github.com/klappe-pm/lynter/security/advisories/new>; never a public issue |

## What to Include

Paste command output as text inside a code fence rather than as a screenshot. Remove anything shaped like a credential before posting. If the problem involves a configuration file, include the `lynter.yaml` or the parts of it that matter.
