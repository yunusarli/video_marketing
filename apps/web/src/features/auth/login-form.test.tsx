import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import * as apiModule from "@/lib/api";
import { apiError, mockApi } from "@/test/mock-api";

import { LoginForm } from "./login-form";

async function fillAndSubmit() {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Email"), "owner@example.com");
  await user.type(screen.getByLabelText("Password"), "devpass");
  await user.click(screen.getByRole("button", { name: "Log in" }));
}

describe("LoginForm", () => {
  it("logs in and goes to the page the visitor was after", async () => {
    const navigate = vi.spyOn(apiModule, "hardNavigate").mockImplementation(() => {});
    const api = mockApi({ "POST /api/auth/login": { email: "owner@example.com" } });
    render(<LoginForm next="/projects/p1/assets" />);
    await fillAndSubmit();

    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/projects/p1/assets"));
    expect(api.calls("POST /api/auth/login")[0]?.body).toEqual({
      email: "owner@example.com",
      password: "devpass",
    });
  });

  it("goes to the projects when `next` points off-site", async () => {
    const navigate = vi.spyOn(apiModule, "hardNavigate").mockImplementation(() => {});
    mockApi({ "POST /api/auth/login": { email: "owner@example.com" } });
    render(<LoginForm next="//evil.example/x" />);
    await fillAndSubmit();
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/projects"));
  });

  it("shows the API's message on a wrong password and stays on the page", async () => {
    const navigate = vi.spyOn(apiModule, "hardNavigate").mockImplementation(() => {});
    mockApi({ "POST /api/auth/login": () => apiError(401, "Wrong email or password") });
    render(<LoginForm />);
    await fillAndSubmit();

    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password");
    expect(navigate).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Log in" })).toBeEnabled();
  });
});
