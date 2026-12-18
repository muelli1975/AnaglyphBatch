# Repository guidance

Before changing GUI appearance, labels, interaction, previews, output paths,
or supplied assets, read [DESIGN_STANDARD_STEREOTOOLS.txt](DESIGN_STANDARD_STEREOTOOLS.txt).
It defines the shared Stereo-Tool standard and explicit per-project differences.

Check the actual current implementation and distinguish agreed targets from
implemented and verified behavior. Preserve this project's processing math and
working workflows; documentation changes do not authorize unrelated runtime changes.
Keep user-supplied assets byte-for-byte unless the user explicitly requests conversion.
When revising the shared standard, synchronize the identical version in all five
repositories: StereoFine, SplatTricia, AnaChroma, Freeda, and AnaglyphBatch.

## Agreed decisions and application startup

Treat Christoph's explicit decisions as requirements for implementation, test builds and releases. Preserve their intent when choosing tools or languages. Before editing, check the relevant agreements. Before building, check the actual diff, entry point and build command against them. If a concrete technical obstacle requires a departure, explain the conflict and obtain Christoph's agreement before implementing it.

Keep `AnaglyphBatch_DE.bat` and `AnaglyphBatch_EN.bat` as the Windows entry points, including their drag-and-drop behavior. Introducing an additional application starter, wrapper or bootstrap process requires Christoph's prior agreement in any language.

In UI text, documentation and release notes, call the images in a stereo pair "linkes Halbbild" and "rechtes Halbbild" in German and "left view" and "right view" in English.

## Release notes

Compare each release with the previous public version, including maintenance updates. Describe what users can now do and which visible problems were fixed. For a first release, explain what the program does. Write the German section first and the English section second in the same file, docs/releases/<version>.md. Use this file for the public release description. Put implementation parameters and individual preset settings in the technical documentation unless Christoph explicitly asks to include them. Preserve essential installation instructions and verified download references.
