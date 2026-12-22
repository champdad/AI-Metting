import hashlib
import hmac
import re
import secrets
import unicodedata
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from . import store
from .collaboration_models import Invitation, LoginSession, MeetingAccess, TaskComment, TaskDetails, Team, TeamMember, User
from .models import Decision, Meeting, Task, utcnow
from .schemas import Line, Priority, Schema, Short, TaskStatus

Role = Literal["admin", "manager", "member"]
MANAGERS = {"admin", "manager"}
COOKIE = "meeting_session"


class Credentials(Schema):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=256)

    @field_validator("email")
    @classmethod
    def valid_email(cls, email):
        return normalize_email(email)


def normalize_email(email):
    email = email.strip().casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
        raise ValueError("Adresse e-mail invalide.")
    return email


class Registration(Credentials):
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)


class Profile(Schema):
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    professional_role: Short | None = None
    department: Short | None = None
    skills: Line | None = None
    photo: str | None = Field(default=None, max_length=700000)

    @field_validator("email")
    @classmethod
    def valid_email(cls, email):
        return normalize_email(email)

    @field_validator("photo")
    @classmethod
    def valid_photo(cls, photo):
        if photo and not re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+", photo):
            raise ValueError("Photo PNG, JPEG ou WEBP attendue.")
        return photo


class TeamInput(Schema):
    name: Short
    description: Line | None = None


class InviteInput(Schema):
    email: str = Field(max_length=254)
    role: Role = "member"

    @field_validator("email")
    @classmethod
    def valid_email(cls, email):
        return normalize_email(email)


class RoleInput(Schema):
    role: Role


class InvitationResponse(Schema):
    accept: bool
    code: str = Field(min_length=16, max_length=100)


class Assignment(Schema):
    assignee_id: UUID | None = None
    review: Literal["accepted", "rejected"] = "accepted"
    title: Short | None = None
    due_date: date | None = None
    priority: Priority | None = None
    version: int = Field(ge=1)


class StatusInput(Schema):
    status: TaskStatus
    version: int = Field(ge=1)


class CommentInput(Schema):
    content: Line


def aware(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600_000)
    return salt + ":" + digest.hex()


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def profile_view(user):
    return {"id": user.id, "name": user.name, **{field: getattr(user, field) for field in Profile.model_fields}}


def membership(session, user, team_id, allowed=None):
    team = session.get(Team, team_id)
    member = session.get(TeamMember, (team_id, user.id))
    if not team or team.archived or not member:
        raise HTTPException(404, "Équipe introuvable.")
    if allowed and member.role not in allowed:
        raise HTTPException(403, "Permission insuffisante.")
    return member


def team_view(team, role):
    return dict(id=team.id, name=team.name, description=team.description, role=role)


def visible_meetings(session, user):
    teams = select(TeamMember.team_id).join(Team, Team.id == TeamMember.team_id).where(
        TeamMember.user_id == user.id, Team.archived.is_(False))
    return select(MeetingAccess.meeting_id).where(or_(
        and_(MeetingAccess.team_id.is_(None), MeetingAccess.owner_id == user.id),
        MeetingAccess.team_id.in_(teams)))


def visible_tasks(session, user):
    manager_teams = select(TeamMember.team_id).where(TeamMember.user_id == user.id,
                                                    TeamMember.role.in_(MANAGERS))
    return select(Task).join(MeetingAccess, MeetingAccess.meeting_id == Task.meeting_id).outerjoin(
        TaskDetails, TaskDetails.task_id == Task.id).where(Task.meeting_id.in_(visible_meetings(session, user)), or_(
        MeetingAccess.team_id.is_(None), MeetingAccess.team_id.in_(manager_teams),
        and_(TaskDetails.assignee_id == user.id, TaskDetails.review == "accepted")))


def meeting_role(session, user, meeting_id, manage=False):
    access = session.get(MeetingAccess, meeting_id)
    if not access:
        raise HTTPException(404, "Réunion introuvable.")
    if access.team_id:
        return membership(session, user, access.team_id, MANAGERS if manage else None).role
    if access.owner_id != user.id:
        raise HTTPException(404, "Réunion introuvable.")
    return "admin"


def meeting_members(session, team_id):
    if not team_id:
        return []
    return list(session.scalars(select(User).join(TeamMember, TeamMember.user_id == User.id).where(
        TeamMember.team_id == team_id)))


def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))


def suggest(task, people):
    from ml.pipeline import sentences, task_details

    owner = task.owner
    if not owner:
        names = list(dict.fromkeys(name for person in people for name in (person.name, person.first_name, person.last_name)))
        items = list(sentences(task.source or task.description))
        if items:
            owner = task_details(items[0], names)["owner"]
    if owner:
        name = normalized(owner.strip())
        matches = [p for p in people if name in {normalized(p.name), normalized(p.first_name), normalized(p.last_name)}]
        if len(matches) == 1:
            return matches[0].id, f"Responsable mentionné : {owner}"
        return None, "Responsable mentionné à confirmer."
    words = set(re.findall(r"\b\w{3,}\b", normalized(task.description)))
    ignored = {"responsable", "manager", "projet", "equipe", "service", "ingenieur", "developpeur", "developper",
               "avec", "pour", "dans", "faire", "doit", "avant", "nous", "une", "les", "des", "will", "must", "the"}
    related = {
        "backend": {"api", "endpoint", "endpoints", "serveur", "server"},
        "frontend": {"interface", "react", "css", "ui"},
        "reseau": {"routeur", "switch", "vpn", "network"},
        "comptable": {"comptabilite", "factures", "facturation", "accounting"},
        "rh": {"recrutement", "recruter", "paie", "ressources"},
        "logistique": {"livraison", "stock", "entrepot"},
    }
    ranked = []
    for person in people:
        expertise = " ".join(filter(None, [person.professional_role, person.department, person.skills]))
        expertise_words = set(re.findall(r"\b\w{2,}\b", normalized(expertise)))
        expanded = set(expertise_words)
        for role_word, terms in related.items():
            if role_word in expertise_words:
                expanded.update(terms)
        matched = (expanded & words) - ignored
        if matched:
            ranked.append((len(matched), person, matched))
    ranked.sort(key=lambda row: row[0], reverse=True)
    if ranked and (len(ranked) == 1 or ranked[0][0] > ranked[1][0]):
        _, person, matches = ranked[0]
        return person.id, "Compétences ou poste : " + ", ".join(sorted(matches))
    return None, "Responsable à confirmer."


def parse_due(value, meeting_date):
    if not value:
        return None
    value = normalized(value.strip())
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    if value in {"demain", "tomorrow"}:
        return meeting_date + timedelta(days=1)
    if value in {"aujourd'hui", "today"}:
        return meeting_date
    weekdays = ["lundi monday", "mardi tuesday", "mercredi wednesday", "jeudi thursday",
                "vendredi friday", "samedi saturday", "dimanche sunday"]
    for index, names in enumerate(weekdays):
        day = value.removeprefix("next ").removesuffix(" prochain")
        if day in names.split():
            days = (index - meeting_date.weekday()) % 7
            if day != value and days == 0:
                days = 7
            return meeting_date + timedelta(days=days)
    if value in {"fin de semaine", "end of week", "end of the week"}:
        return meeting_date + timedelta(days=(4 - meeting_date.weekday()) % 7)
    if value in {"fin du mois", "end of month", "end of the month"}:
        return meeting_date.replace(day=monthrange(meeting_date.year, meeting_date.month)[1])
    for pattern in ("%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    numeric = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2}))?", value)
    months = ["janvier january", "fevrier february", "mars march", "avril april", "mai may", "juin june",
              "juillet july", "aout august", "septembre september", "octobre october", "novembre november", "decembre december"]
    french = re.fullmatch(r"(\d{1,2})(?:er)? (\w+)(?: (\d{4}))?", value)
    english = re.fullmatch(r"(\w+) (\d{1,2})(?:st|nd|rd|th)?(?:,? (\d{4}))?", value)
    try:
        if numeric:
            day, month, year = numeric.groups()
            return date(2000 + int(year) if year else meeting_date.year, int(month), int(day))
        if french or english:
            day, month, year = french.groups() if french else (english[2], english[1], english[3])
            month_number = next((i for i, names in enumerate(months, 1) if month in names.split()), None)
            if month_number:
                return date(int(year) if year else meeting_date.year, month_number, int(day))
    except ValueError:
        return None
    return None


def initialize_tasks(session, meeting, team_id, legacy=False):
    people = meeting_members(session, team_id)
    session.flush()
    for task in meeting.tasks:
        if session.get(TaskDetails, task.id):
            continue
        suggestion, reason = suggest(task, people) if team_id else (None, None)
        session.add(TaskDetails(task_id=task.id, title=task.description[:180], created_at=meeting.created_at if legacy else utcnow(),
                                due_date=parse_due(task.deadline, meeting.meeting_date),
                                suggested_id=suggestion, suggestion_reason=reason,
                                review="proposed" if team_id else "accepted",
                                waiting=legacy and task.status == "Pending"))
    session.flush()


def task_info(session, task):
    details = session.get(TaskDetails, task.id)
    if not details:
        return {}
    assignee = session.get(User, details.assignee_id) if details.assignee_id else None
    suggested = session.get(User, details.suggested_id) if details.suggested_id else None
    # The existing extractor keeps the previous sentence as decision context.
    # Link decisions only when that evidence explicitly contains the action.
    related = [decision.text for decision in session.scalars(select(Decision).where(Decision.meeting_id == task.meeting_id))
               if decision.context and normalized(task.description) in normalized(decision.context)]
    return dict(title=details.title, created_at=details.created_at, due_date=details.due_date,
                assignee_id=details.assignee_id, assignee_name=assignee.name if assignee else None,
                suggested_id=details.suggested_id, suggested_name=suggested.name if suggested else None,
                suggestion_reason=details.suggestion_reason, review=details.review,
                status="Waiting" if details.waiting else task.status, related_decisions=related)


def task_access(session, user, task_id, manage=False):
    task = store.lookup(session, Task, task_id)
    role = meeting_role(session, user, task.meeting_id, manage)
    details = session.get(TaskDetails, task.id)
    if role == "member" and (not details or details.assignee_id != user.id or details.review != "accepted"):
        raise HTTPException(403, "Cette tâche ne vous est pas attribuée.")
    return task, details


def set_status(task, details, status):
    task.status = "Pending" if status == "Waiting" else status
    if details:
        details.waiting = status == "Waiting"


def register_collaboration(app, db):
    api = "/api/v1"

    def current_user(request: Request, session=Depends(db)):
        token = request.cookies.get(COOKIE)
        login = session.get(LoginSession, token_hash(token)) if token else None
        if not login or aware(login.expires_at) <= utcnow():
            raise HTTPException(401, "Connectez-vous pour accéder à cet espace.")
        return store.lookup(session, User, login.user_id)

    def sign_in(session, user, response, request):
        token = secrets.token_urlsafe(32)
        session.execute(delete(LoginSession).where(LoginSession.expires_at <= utcnow()))
        session.add(LoginSession(token_hash=token_hash(token), user_id=user.id,
                                 expires_at=utcnow() + timedelta(days=7)))
        session.commit()
        response.set_cookie(COOKIE, token, httponly=True, secure=request.url.scheme == "https",
                            samesite="strict", max_age=7 * 86400, path="/")
        return profile_view(user)

    @app.post(api + "/auth/register", status_code=201)
    def register(payload: Registration, request: Request, response: Response, session=Depends(db)):
        user = User(email=payload.email, first_name=payload.first_name, last_name=payload.last_name,
                    password_hash=password_hash(payload.password))
        session.add(user)
        try:
            session.flush()
        except IntegrityError as exc:
            raise HTTPException(409, "Cette adresse est déjà utilisée.") from exc
        if session.scalar(select(func.count(User.id))) == 1:
            for meeting in session.scalars(select(Meeting).where(~Meeting.id.in_(select(MeetingAccess.meeting_id)))):
                session.add(MeetingAccess(meeting_id=meeting.id, owner_id=user.id))
                initialize_tasks(session, meeting, None, legacy=True)
        return sign_in(session, user, response, request)

    @app.post(api + "/auth/login")
    def login(payload: Credentials, request: Request, response: Response, session=Depends(db)):
        user = session.scalar(select(User).where(User.email == payload.email))
        stored = user.password_hash if user else password_hash("invalid-password")
        if not hmac.compare_digest(stored, password_hash(payload.password, stored.split(":")[0])) or not user:
            raise HTTPException(401, "Identifiants incorrects.")
        return sign_in(session, user, response, request)

    @app.post(api + "/auth/logout", status_code=204)
    def logout(request: Request, session=Depends(db)):
        token = request.cookies.get(COOKIE)
        if token:
            session.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(token)))
            session.commit()
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/")
        return response

    @app.get(api + "/users/profile")
    def profile(user=Depends(current_user)):
        return profile_view(user)

    @app.put(api + "/users/profile")
    def edit_profile(payload: Profile, user=Depends(current_user), session=Depends(db)):
        for key, value in payload.model_dump().items():
            setattr(user, key, value)
        try:
            session.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Cette adresse est déjà utilisée.") from exc
        return profile_view(user)

    @app.get(api + "/teams")
    def teams(user=Depends(current_user), session=Depends(db)):
        rows = session.execute(select(Team, TeamMember.role).join(TeamMember).where(
            TeamMember.user_id == user.id, Team.archived.is_(False)).order_by(Team.name))
        return [team_view(team, role) for team, role in rows]

    @app.post(api + "/teams", status_code=201)
    def create_team(payload: TeamInput, user=Depends(current_user), session=Depends(db)):
        team = Team(**payload.model_dump())
        session.add(team)
        session.flush()
        session.add(TeamMember(team_id=team.id, user_id=user.id, role="admin"))
        session.commit()
        return team_view(team, "admin")

    @app.put(api + "/teams/{team_id}")
    def edit_team(team_id: UUID, payload: TeamInput, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        team = session.get(Team, team_id)
        team.name, team.description = payload.name, payload.description
        session.commit()
        return team_view(team, "admin")

    @app.delete(api + "/teams/{team_id}", status_code=204)
    def archive_team(team_id: UUID, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        session.get(Team, team_id).archived = True
        session.execute(update(Invitation).where(Invitation.team_id == team_id, Invitation.status == "pending")
                        .values(status="expired"))
        session.commit()
        return Response(status_code=204)

    @app.get(api + "/teams/{team_id}/members")
    def members(team_id: UUID, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id)
        return [dict(**profile_view(person), role=role) for person, role in session.execute(
            select(User, TeamMember.role).join(TeamMember).where(TeamMember.team_id == team_id))]

    def prevent_last_admin(session, member):
        # Serialize membership changes on the team before checking the invariant.
        session.execute(update(Team).where(Team.id == member.team_id).values(name=Team.name)
                        .execution_options(synchronize_session=False))
        session.refresh(member)
        if member.role == "admin" and session.scalar(select(func.count()).select_from(TeamMember).where(
            TeamMember.team_id == member.team_id, TeamMember.role == "admin")) <= 1:
            raise HTTPException(409, "L’équipe doit conserver au moins un administrateur.")

    @app.put(api + "/teams/{team_id}/members/{member_id}")
    def edit_member(team_id: UUID, member_id: UUID, payload: RoleInput,
                    user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        member = store.lookup(session, TeamMember, (team_id, member_id))
        if payload.role != "admin":
            prevent_last_admin(session, member)
        member.role = payload.role
        session.commit()
        return {"role": member.role}

    @app.delete(api + "/teams/{team_id}/members/{member_id}", status_code=204)
    def remove_member(team_id: UUID, member_id: UUID, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        member = store.lookup(session, TeamMember, (team_id, member_id))
        prevent_last_admin(session, member)
        scoped_tasks = select(Task.id).join(MeetingAccess, MeetingAccess.meeting_id == Task.meeting_id).where(
            MeetingAccess.team_id == team_id)
        released = select(TaskDetails.task_id).where(TaskDetails.task_id.in_(scoped_tasks),
                                                     TaskDetails.assignee_id == member_id)
        session.execute(update(Task).where(Task.id.in_(released)).values(owner=None))
        session.execute(update(TaskDetails).where(TaskDetails.task_id.in_(scoped_tasks),
                        TaskDetails.assignee_id == member_id).values(assignee_id=None, review="proposed"))
        session.execute(update(TaskDetails).where(TaskDetails.task_id.in_(scoped_tasks),
                        TaskDetails.suggested_id == member_id).values(suggested_id=None, suggestion_reason=None))
        session.delete(member)
        session.commit()
        return Response(status_code=204)

    def expire_invitations(session):
        session.execute(update(Invitation).where(Invitation.status == "pending", Invitation.expires_at <= utcnow())
                        .values(status="expired").execution_options(synchronize_session="fetch"))

    def invite_view(invite, team_name):
        return dict(id=invite.id, team_id=invite.team_id, team_name=team_name, email=invite.email,
                    role=invite.role, status=invite.status, expires_at=invite.expires_at)

    @app.get(api + "/teams/{team_id}/invitations")
    def invitations(team_id: UUID, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        expire_invitations(session)
        result = [invite_view(i, session.get(Team, team_id).name) for i in session.scalars(
            select(Invitation).where(Invitation.team_id == team_id))]
        session.commit()
        return result

    @app.post(api + "/teams/{team_id}/invitations", status_code=201)
    def invite(team_id: UUID, payload: InviteInput, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        expire_invitations(session)
        existing = session.scalar(select(User).where(User.email == payload.email))
        if existing and session.get(TeamMember, (team_id, existing.id)):
            raise HTTPException(409, "Cette personne fait déjà partie de l’équipe.")
        if session.scalar(select(Invitation.id).where(Invitation.team_id == team_id,
                          Invitation.email == payload.email, Invitation.status == "pending")):
            raise HTTPException(409, "Une invitation est déjà en attente.")
        code = secrets.token_urlsafe(24)
        invitation = Invitation(team_id=team_id, **payload.model_dump(), code_hash=token_hash(code),
                                expires_at=utcnow() + timedelta(days=7))
        session.add(invitation)
        try:
            session.commit()
        except IntegrityError as exc:
            raise HTTPException(409, "Une invitation est déjà en attente.") from exc
        return dict(**invite_view(invitation, session.get(Team, team_id).name), code=code)

    @app.delete(api + "/teams/{team_id}/invitations/{invitation_id}", status_code=204)
    def cancel_invite(team_id: UUID, invitation_id: UUID, user=Depends(current_user), session=Depends(db)):
        membership(session, user, team_id, {"admin"})
        invite = store.lookup(session, Invitation, invitation_id)
        if invite.team_id != team_id or invite.status != "pending":
            raise HTTPException(404, "Invitation en attente introuvable.")
        invite.status = "expired"
        session.commit()
        return Response(status_code=204)

    @app.get(api + "/invitations")
    def inbox(user=Depends(current_user), session=Depends(db)):
        expire_invitations(session)
        result = [invite_view(i, name) for i, name in session.execute(
            select(Invitation, Team.name).join(Team).where(Invitation.email == user.email))]
        session.commit()
        return result

    @app.post(api + "/invitations/{invitation_id}/respond")
    def respond(invitation_id: UUID, payload: InvitationResponse, user=Depends(current_user), session=Depends(db)):
        invitation = store.lookup(session, Invitation, invitation_id)
        if invitation.email != user.email:
            raise HTTPException(404, "Invitation introuvable.")
        if not hmac.compare_digest(invitation.code_hash, token_hash(payload.code)):
            raise HTTPException(403, "Code d’invitation incorrect.")
        expire_invitations(session)
        session.refresh(invitation)
        if invitation.status != "pending" or session.get(Team, invitation.team_id).archived:
            session.commit()
            raise HTTPException(409, "Cette invitation n’est plus disponible.")
        changed = session.execute(update(Invitation).where(Invitation.id == invitation.id,
            Invitation.status == "pending", Invitation.expires_at > utcnow())
            .values(status="accepted" if payload.accept else "declined").execution_options(synchronize_session="fetch"))
        if changed.rowcount != 1:
            raise HTTPException(409, "Cette invitation n’est plus disponible.")
        if payload.accept and not session.get(TeamMember, (invitation.team_id, user.id)):
            session.add(TeamMember(team_id=invitation.team_id, user_id=user.id, role=invitation.role))
        session.commit()
        return invite_view(invitation, session.get(Team, invitation.team_id).name)

    @app.put(api + "/tasks/{task_id}/assign")
    def assign(task_id: UUID, payload: Assignment, user=Depends(current_user), session=Depends(db)):
        task, details = task_access(session, user, task_id, manage=True)
        meeting = store.lookup(session, Meeting, task.meeting_id)
        access = session.get(MeetingAccess, meeting.id)
        if not details or not access.team_id:
            raise HTTPException(422, "Cette tâche doit appartenir à une équipe.")
        if payload.assignee_id and not session.get(TeamMember, (access.team_id, payload.assignee_id)):
            raise HTTPException(422, "Le responsable doit être membre de l’équipe.")
        store.claim(session, meeting, payload.version, preserve_state=True)
        previous_assignee = details.assignee_id
        details.review = payload.review
        details.assignee_id = payload.assignee_id if payload.review == "accepted" else None
        if payload.review == "accepted" or previous_assignee:
            task.owner = session.get(User, details.assignee_id).name if details.assignee_id else None
        if payload.title:
            details.title = payload.title
        if "due_date" in payload.model_fields_set:
            details.due_date = payload.due_date
            task.deadline = payload.due_date.isoformat() if payload.due_date else None
        if payload.priority:
            task.priority = payload.priority
        session.commit()
        return task_info(session, task)

    @app.patch(api + "/tasks/{task_id}/status")
    def task_status(task_id: UUID, payload: StatusInput, user=Depends(current_user), session=Depends(db)):
        task, details = task_access(session, user, task_id)
        if details and details.review != "accepted":
            raise HTTPException(409, "Validez d’abord la proposition de tâche.")
        meeting = store.lookup(session, Meeting, task.meeting_id)
        store.claim(session, meeting, payload.version, preserve_state=True)
        set_status(task, details, payload.status)
        session.commit()
        return {"status": payload.status}

    @app.get(api + "/tasks/{task_id}/comments")
    def comments(task_id: UUID, user=Depends(current_user), session=Depends(db)):
        task_access(session, user, task_id)
        return [dict(id=comment.id, content=comment.content, created_at=comment.created_at, author=name)
                for comment, name in [(c, session.get(User, c.author_id).name) for c in session.scalars(
                    select(TaskComment).where(TaskComment.task_id == task_id).order_by(TaskComment.created_at))]]

    @app.post(api + "/tasks/{task_id}/comments", status_code=201)
    def add_comment(task_id: UUID, payload: CommentInput, user=Depends(current_user), session=Depends(db)):
        task_access(session, user, task_id)
        comment = TaskComment(task_id=task_id, author_id=user.id, content=payload.content)
        session.add(comment)
        session.commit()
        return dict(id=comment.id, content=comment.content, created_at=comment.created_at, author=user.name)

    return current_user
