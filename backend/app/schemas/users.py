from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    display_name: str = Field(min_length=1, max_length=100)
    email: EmailStr | None = None
    password: str = Field(min_length=8, max_length=200)
    role_id: int


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    role_id: int | None = None
    is_active: bool | None = None
    # Restablecer la contraseña de otro usuario.
    password: str | None = Field(default=None, min_length=8, max_length=200)


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    permissions: list[str]
    is_system: bool


class RoleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    description: str = ""
    permissions: list[str] = []


class RoleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=50)
    description: str | None = None
    permissions: list[str] | None = None


class PermissionOut(BaseModel):
    code: str
    label: str
