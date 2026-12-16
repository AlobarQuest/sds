"""The npm registry module: a dependency's latest version, and the advisory data for one installed
version, from the public registry.

`reader.NpmRegistryReader` sends one GET for a dependency's latest version and gives the version, or
couldn't check with a reason. Its `vulnerability` reads the registry's advisory data for an
installed version and, when an advisory's range holds it, the published versions, and gives not
vulnerable, vulnerable with the advisories, their range, and the fix or none, or couldn't check
(`advisories`). Intake's npm reporter (`sds.intake.npm_updates`) asks it.
"""
