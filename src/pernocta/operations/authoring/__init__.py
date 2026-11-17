"""Authoring (cli.md §5.7, §5.8, api.md §4.9, §4.10): writing elements, ports, connections,
invariants, views and template instances. The command line has a command for each sort of
change (`terminal`); the MCP server has four tools in the records' own shape (`agent`). Both
write through the session, which checks a change before writing it."""

from pernocta.operations.authoring import agent, terminal

OPERATIONS = (*terminal.OPERATIONS, *agent.OPERATIONS)
