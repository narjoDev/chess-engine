from enum import Enum
from dataclasses import dataclass
from typing import Optional


class Color(Enum):
    WHITE = "WHITE"
    BLACK = "BLACK"

    @property
    def opposite(self) -> "Color":
        return Color.WHITE if self is Color.BLACK else Color.BLACK


class PieceType(Enum):
    KING = "KING"
    QUEEN = "QUEEN"
    ROOK = "ROOK"
    BISHOP = "BISHOP"
    KNIGHT = "KNIGHT"
    PAWN = "PAWN"

    def attack_direction(self, color: Color) -> set[tuple[int, int]]:
        # (file, rank) offset convention e.g. e4

        diagonals = {(-1, -1), (-1, 1), (1, -1), (1, 1)}
        horizontal_vertical = {(0, 1), (0, -1), (1, 0), (-1, 0)}

        if self == PieceType.ROOK:
            return horizontal_vertical
        elif self in {PieceType.KING, PieceType.QUEEN}:
            return horizontal_vertical | diagonals
        elif self == PieceType.BISHOP:
            return diagonals
        elif self == PieceType.KNIGHT:
            return {
                (-2, -1),
                (-2, 1),
                (2, -1),
                (2, 1),
                (1, 2),
                (1, -2),
                (-1, 2),
                (-1, -2),
            }
        elif self == PieceType.PAWN:
            dir = PieceType.pawn_direction_sign(color)
            return {(-1, dir * 1), (1, dir * 1)}
        else:
            raise ValueError(f"Unknown enum {self}")

    def move_direction(self, color: Color):
        if self != PieceType.PAWN:
            return self.attack_direction(color)

        # PAWN
        return {(0, PieceType.pawn_direction_sign(color) * 1)}

    @staticmethod
    def pawn_direction_sign(color: Color) -> int:
        return 1 if color == Color.WHITE else -1

    def can_only_move_distance_1(self) -> bool:
        return self in {PieceType.KING, PieceType.KNIGHT, PieceType.PAWN}


class File(Enum):
    A = 1
    B = 2
    C = 3
    D = 4
    E = 5
    F = 6
    G = 7
    H = 8

    @classmethod
    def is_within_bounds(cls, value: int) -> bool:
        return value >= 1 and value <= 8


def is_rank_within_bounds(value: int) -> bool:
    return value >= 1 and value <= 8


@dataclass(frozen=True)
class Square:
    file: File
    rank: int

    def __post_init__(self):
        assert self.rank >= 1 and self.rank <= 8

    def offset(self, offset_file: int, offset_rank: int) -> Optional["Square"]:
        new_file_value: int = self.file.value + offset_file
        if not File.is_within_bounds(new_file_value):
            return None

        new_rank_value: int = self.rank + offset_rank
        if not is_rank_within_bounds(new_rank_value):
            return None

        return Square(File(new_file_value), new_rank_value)

    def __repr__(self):
        return f"{self.file.name}{self.rank}"


@dataclass(frozen=True)
class CastleRookMoveInfo:
    start: Square
    end: Square


@dataclass(frozen=True)
class Move:
    start: Square
    end: Square
    en_passant_captured_square: Optional[Square] = None
    castle_rook_move_info: Optional[CastleRookMoveInfo] = None


class Piece:
    def __init__(self, color: Color, piece_type: PieceType, square: Square):
        self.color = color
        self.piece_type = piece_type
        self.square = square
        self.number_of_moves: int = 0


@dataclass
class HistoryItem:
    move: Move
    captured_piece: Optional[Piece] = None
    # TODO: handle castling
    # TODO: handle promotion


class GameState:
    def __init__(self, pieces: Optional[list[Piece]] = None):
        self.pieces = pieces or [
            Piece(Color.WHITE, PieceType.ROOK, Square(File.A, 1)),
            Piece(Color.WHITE, PieceType.KNIGHT, Square(File.B, 1)),
            Piece(Color.WHITE, PieceType.BISHOP, Square(File.C, 1)),
            Piece(Color.WHITE, PieceType.QUEEN, Square(File.D, 1)),
            Piece(Color.WHITE, PieceType.KING, Square(File.E, 1)),
            Piece(Color.WHITE, PieceType.BISHOP, Square(File.F, 1)),
            Piece(Color.WHITE, PieceType.KNIGHT, Square(File.G, 1)),
            Piece(Color.WHITE, PieceType.ROOK, Square(File.H, 1)),
            *[Piece(Color.WHITE, PieceType.PAWN, Square(file, 2)) for file in File],
            *[Piece(Color.BLACK, PieceType.PAWN, Square(file, 7)) for file in File],
            Piece(Color.BLACK, PieceType.ROOK, Square(File.A, 8)),
            Piece(Color.BLACK, PieceType.KNIGHT, Square(File.B, 8)),
            Piece(Color.BLACK, PieceType.BISHOP, Square(File.C, 8)),
            Piece(Color.BLACK, PieceType.QUEEN, Square(File.D, 8)),
            Piece(Color.BLACK, PieceType.KING, Square(File.E, 8)),
            Piece(Color.BLACK, PieceType.BISHOP, Square(File.F, 8)),
            Piece(Color.BLACK, PieceType.KNIGHT, Square(File.G, 8)),
            Piece(Color.BLACK, PieceType.ROOK, Square(File.H, 8)),
        ]

        self.board: dict[Square, Piece] = {piece.square: piece for piece in self.pieces}
        self.mover = Color.WHITE
        self.history: list[HistoryItem] = []

    def is_move_legal(self, move: Move) -> bool:
        """Check if a move (start square, end square) is legal.
        Checks include:
            - the start square contains a piece
            - it is the moving player's turn
            - end square is included in movable squares
                - (the piece can move in the direction specified)
                - (the piece is not blocked from the end square)
            - if the move captures, the captured piece is the opposite color
            - if the move is a pawn capture, it is either:
                - en passant OR
                - there is a piece in the end square
            - the move does not place the mover in check (handles pins)
        """
        # the start square contains a piece
        moving_piece = self.board.get(move.start)
        if not moving_piece:
            return False

        # it is the moving player's turn
        if moving_piece.color != self.mover:
            return False

        # the piece could plausibly move there
        if move not in self.get_piece_moves_pre_legal(moving_piece):
            return False

        # pawn behavior breaks from the general pattern
        if moving_piece.piece_type == PieceType.PAWN:
            # if move is pawn capturing (no special case for moves forward)
            if move.start.file != move.end.file:
                if move.en_passant_captured_square:
                    # TODO en passant
                    pass
                else:  # normal pawn capture
                    captured_piece = self.board.get(move.end)
                    # diagonal pawn move only legal if there is a piece to capture
                    if not captured_piece or captured_piece.color == moving_piece.color:
                        return False
        else:  # not a pawn
            # if the move captures, the captured piece is the opposite color
            captured_piece = self.board.get(move.end)
            if captured_piece and captured_piece.color == moving_piece.color:
                return False

        # the move does not place the mover in check (handles pins)
        self.make_move(move)
        is_in_check = self.is_color_in_check(moving_piece.color)
        self.unmake_last_move()
        if is_in_check:
            return False

        return True

    def get_legal_moves(self) -> list[Move]:
        """Get all legal moves for the current player."""
        mover_pieces = [piece for piece in self.pieces if piece.color == self.mover]

        legal_moves = []
        for piece in mover_pieces:
            for move in self.get_piece_moves_pre_legal(piece):
                if self.is_move_legal(move):
                    legal_moves.append(move)

        return legal_moves

    def is_color_in_check(self, color: Color) -> bool:
        # check if king square is in enemy's attack squares

        king_square = None
        for piece in self.pieces:
            if piece.color == color and piece.piece_type == PieceType.KING:
                king_square = piece.square
                break

        enemy_attack_squares = self.get_all_attack_squares(color.opposite)

        return king_square in enemy_attack_squares

    def get_all_attack_squares(self, color):
        all_attack_squares = []
        for piece in self.pieces:
            if piece.color == color:
                all_attack_squares += [
                    move.end for move in self.get_piece_attack_moves_pre_legal(piece)
                ]
        return all_attack_squares

    def is_mover_checkmated(self) -> bool:
        return self.is_color_in_check(self.mover) and len(self.get_legal_moves()) == 0

    def make_move(self, move: Move) -> None:
        """Makes move assuming the move is legal"""

        if move.en_passant_captured_square:
            captured_piece = self.board.get(move.en_passant_captured_square)
        else:
            captured_piece = self.board.get(move.end)

        self.history.append(HistoryItem(move=move, captured_piece=captured_piece))

        if captured_piece:
            # Remove captured piece
            self.pieces = [piece for piece in self.pieces if piece != captured_piece]
            del self.board[captured_piece.square]

        # Move the piece
        move_piece = self.board[move.start]
        move_piece.number_of_moves += 1
        move_piece.square = move.end
        self.board[move.end] = move_piece
        del self.board[move.start]

        # Move the castled rook
        if move.castle_rook_move_info:
            rook = self.board[move.castle_rook_move_info.start]
            rook.number_of_moves += 1
            self.board[move.castle_rook_move_info.end] = rook
            del self.board[move.castle_rook_move_info.start]

        self.mover = Color.BLACK if self.mover == Color.WHITE else Color.WHITE

    def unmake_last_move(self):
        # Remove history
        history_item = self.history.pop()
        move = history_item.move
        captured_piece = history_item.captured_piece
        moved_piece = self.board[move.end]

        # Restore containers (self.pieces and self.board)
        self.board[move.start] = moved_piece
        del self.board[move.end]
        if captured_piece:
            self.board[captured_piece.square] = captured_piece
            self.pieces.append(captured_piece)

        # Move the piece back
        moved_piece.number_of_moves -= 1
        moved_piece.square = move.start

        # Move the castled rook back
        if move.castle_rook_move_info:
            rook = self.board[move.castle_rook_move_info.end]
            rook.number_of_moves -= 1
            self.board[move.castle_rook_move_info.start] = rook
            del self.board[move.castle_rook_move_info.end]

        self.mover = Color.BLACK if self.mover == Color.WHITE else Color.WHITE

    def get_piece_attack_moves_pre_legal(self, piece: Piece) -> list[Move]:
        # NOTE: includes moves to threatened squares that might not be movable (in the case of pawns)

        # takes into account:
        # blocks? yes
        # piece being pinned? no
        # includes both captures and empty squares

        # pawns: flip per color

        # TODO: handle en passant

        BOARD_DIM = 8

        attacked_squares = []

        # for my piece, visit every possible "direction"
        for direction in piece.piece_type.attack_direction(piece.color):
            direction_file, direction_rank = direction

            # for pieces that can move more than 1 distance, iterate until blocked
            if piece.piece_type.can_only_move_distance_1():
                distance_limit = 1
            else:
                distance_limit = BOARD_DIM

            for distance in range(1, distance_limit + 1):
                offset_file = distance * direction_file
                offset_rank = distance * direction_rank

                candidate_square: Optional[Square] = piece.square.offset(
                    offset_file, offset_rank
                )
                # bounds check
                if not candidate_square:
                    break

                # square already occupied check
                if candidate_square in self.board:
                    existing_piece = self.board[candidate_square]
                    is_same_color = piece.color == existing_piece.color

                    if not is_same_color:
                        attacked_squares.append(candidate_square)
                    break
                else:
                    attacked_squares.append(candidate_square)

        return [Move(start=piece.square, end=square) for square in attacked_squares]

    def get_piece_moves_pre_legal(self, piece: Piece) -> list[Move]:
        """Returns all moves for a piece, including all legal moves and maybe some illegal ones
        Calls `get_piece_attack_moves_pre_legal` and only different for `PAWN`s, which attack and move different squares
        Includes all attacked squares as attack moves
        Does not consider whether the move places the player's king in check
        """

        moves = self.get_piece_attack_moves_pre_legal(piece)

        if piece.piece_type == PieceType.PAWN:
            return moves + self.get_pawn_movement_moves(piece)
        elif piece.piece_type == PieceType.KING:
            return moves + self.get_king_castle_moves(piece)
        else:
            return moves

    def get_pawn_movement_moves(self, piece: Piece) -> list[Move]:
        moves = []

        # Pawn move by 1
        pawn_move_1_offsets: set[tuple[int, int]] = piece.piece_type.move_direction(
            piece.color
        )
        for f, r in pawn_move_1_offsets:
            square = piece.square.offset(f, r)
            if not square:
                break
            if square in self.board:
                break
            moves.append(Move(start=piece.square, end=square))

            # Pawn move by 2
            if piece.number_of_moves == 0:
                square = piece.square.offset(f, r * 2)
                if square and square not in self.board:
                    moves.append(Move(start=piece.square, end=square))

        return moves

    def get_king_castle_moves(self, piece: Piece) -> list[Move]:

        # king hasn't moved && rook hasn't moved && nothing in between && king and squares king moves through can't be attacked

        moves = []

        hasnt_moved = piece.number_of_moves == 0
        if not hasnt_moved:
            return moves

        for direction, rook_start_file in {(-1, File.A), (1, File.H)}:
            KING_CASTLE_MOVEMENT_SQUARES = 2
            king_destination_square = piece.square.offset(
                offset_file=direction * KING_CASTLE_MOVEMENT_SQUARES, offset_rank=0
            )
            rook_destination_square = piece.square.offset(
                offset_file=direction, offset_rank=0
            )
            assert king_destination_square
            assert rook_destination_square

            # Check that our rook hasn't moved
            rook_start_square = Square(rook_start_file, piece.square.rank)
            rook: Optional[Piece] = self.board.get(rook_start_square)
            if not (
                rook
                and rook.piece_type == PieceType.ROOK
                and rook.number_of_moves == 0
                and rook.color == piece.color
            ):
                continue

            # Check squares not occupied (do this by iterating towards `direction` until we hit the rook)
            are_inner_squares_all_empty = True
            iter_square = piece.square.offset(offset_file=direction, offset_rank=0)
            while iter_square and iter_square != rook_start_square:
                if self.board.get(iter_square):
                    are_inner_squares_all_empty = False
                    break

                iter_square = iter_square.offset(offset_file=direction, offset_rank=0)

            if not are_inner_squares_all_empty:
                continue

            # Check squares not attacked
            squares_to_check = [
                piece.square,
                king_destination_square,
                rook_destination_square,
            ]
            enemy_attack_squares = self.get_all_attack_squares(piece.color.opposite)
            if set(squares_to_check) & set(enemy_attack_squares):
                continue
            moves.append(
                Move(
                    start=piece.square,
                    end=king_destination_square,
                    castle_rook_move_info=CastleRookMoveInfo(
                        start=rook_start_square, end=rook_destination_square
                    ),
                )
            )

        return moves
