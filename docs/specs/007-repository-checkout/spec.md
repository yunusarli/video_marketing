# Spec 007: Repository checkout for agents

- **Status:** draft
- **Plan:** `plan.md` sections 2, 4.1 and 5.2
- **Decisions:** ADR-0006, ADR-0013, ADR-0014, ADR-0017

## Goal

A project can name its app's GitHub repository. The platform keeps a read-only copy of it in the project's folder, and every agent can read it: the code, the texts and the images. The agents learn what the app does from the app itself, and can copy its images into their own work.

## Non-goals

- Writing to the repository in any form: no commits, branches, issues or pull requests.
- A GitHub connector or any GitHub tool for the agents. They read files; only the platform talks to GitHub.
- More than one repository per project, hosts other than GitHub, and git history. The copy is the latest state of one branch.
- Refreshing on every push. The copy is refreshed daily and on request.
- Replacing uploads. Uploaded screenshots and logos stay as they are.

## Behavior

On the project page the owner enters the repository's address and, optionally, a branch; without one the repository's default branch is used. Saving starts a background job that fetches the repository into the project's folder. The page shows the state of the copy: never fetched, fetching, fetched (when, and which commit), or failed with the reason. A button fetches again. The copy is also refreshed once a day. Removing the address deletes the copy.

All repositories are private and belong to one GitHub account. The platform reads them with one read-only token, `GITHUB_TOKEN`. The token is used only by the fetch and is never written into the project's folder or shown to an agent.

Every agent of the project, at project, profile and format level, is told in its brief that the repository is there, where it is, and which commit it is at. Each can list, search and read its files, including images. No agent can change, add or delete anything in it. An agent that wants to use a file from the repository copies it into its own folder with a tool and works with that copy; rendered videos only ever use files from the format's own folder.

## Acceptance criteria

- [ ] A project accepts a GitHub repository address and an optional branch; an address that is not a GitHub repository is refused with a clear message.
- [ ] Saving an address queues one fetch; saving the same address again while a fetch is waiting does not queue a second one.
- [ ] After a fetch the project's folder holds the files of the branch's latest commit, and the project records the commit and the time.
- [ ] A second fetch after the repository changed brings the new files and removes the deleted ones.
- [ ] The daily tick queues a fetch for every project with a repository, once per day.
- [ ] A fetch that fails records the reason on the project, leaves the previous copy in place, and raises a warning notification; the next successful fetch clears it.
- [ ] Without `GITHUB_TOKEN`, saving an address is refused with a message that names the missing setting.
- [ ] The token appears in no file under the project's folder after a fetch.
- [ ] The brief of every agent role names the repository folder and its commit when a copy exists, and says nothing about a repository when there is none.
- [ ] Every agent role can read a file of its project's copy; a write, edit or delete inside the copy is refused.
- [ ] An agent cannot read the copy of another project.
- [ ] The copy tool puts a repository file into the agent's own folder and refuses a source outside the copy or a target outside the agent's folder.
- [ ] Removing the address deletes the copy and its recorded state.
- [ ] The project page shows the state of the copy and offers the fetch button.

## Edge cases

- The branch does not exist, the repository is not found, or the token has no access: the fetch fails with that reason; it is not retried until the next daily fetch or the button.
- A fetch is running when another is requested: the second one waits for the first; they never run together on one project.
- The worker stops during a fetch: the job is retried and the previous copy is still complete.
- The address is changed to another repository: the old copy is replaced, never mixed.
- A chat is open while the copy is refreshed: the agent reads the new files from its next message on.
- The project is deleted: its copy goes with its folder.

## Open questions

None.
