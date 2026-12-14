---
title: Assistente LabMeC NeoPZ
emoji: 🧮
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
short_description: NeoPZ code assistant with compile-and-run validation
---

# Assistente LabMeC — NeoPZ

Code assistant for the [NeoPZ](https://github.com/labmec/neopz) finite element
library. Every answer is checked against the real NeoPZ sources (classes,
headers and methods), and the generated C++ is compiled and run against a
NeoPZ build inside this Space before it is shown.

Ask in the chat box, for example:

- "Create a 2D quadrilateral mesh of a unit square and solve a Poisson problem with H1 elements."
- "How do I apply a Dirichlet condition with TPZBndCondT?"
- "Refine a TPZGeoMesh uniformly twice and print the number of elements."

The first answer after the Space wakes up takes about a minute (models load).
Each answer usually takes 15 to 60 seconds.
